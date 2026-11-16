"""Keep every link between tenant rows inside one organization.

Rows carry organization_id, but a foreign key such as embryos.donor_id is only an id. An endpoint that stores the id
it was sent lets one organization attach its OPU sessions, IVF batches, embryos or logs to another organization's
donor, session or transfer, and then read the parent back through the join (a donor's tag showed up in the other
organization's lab inventory). Only the transfer endpoints checked their links, so the rule is enforced here, on
every flush, for every write path: API routes, the importers and scripts alike.

A new or changed row may only reference a row of its own organization. A reference to a row that does not exist is
refused with the same message, so the error never tells "someone else's" from "missing". Links to users and to the
organizations table itself are not tenant data and are not checked.
"""

from collections import defaultdict

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session as SASession
from sqlalchemy.orm.interfaces import MANYTOONE

_UNCHECKED_TABLES = {"organizations", "users"}


class CrossOrganizationReference(Exception):
    """A row referenced another organization's row, or a row that does not exist."""

    def __init__(self, field: str):
        self.field = field
        super().__init__(f"{field} does not identify a record in your organization")


def _checked_target(column):
    table = column.table
    return table.name not in _UNCHECKED_TABLES and "organization_id" in table.c


@event.listens_for(SASession, "before_flush")
def _refuse_cross_organization_references(session, _flush_context, _instances):
    wanted = defaultdict(set)  # referenced key column -> ids to look up
    checks = []  # (field, referenced key column, id, organization_id of the referencing row)
    for instance in list(session.new) + list(session.dirty):
        organization_id = getattr(instance, "organization_id", None)
        if organization_id is None:
            continue
        state = inspect(instance)
        is_new = instance in session.new
        for prop in state.mapper.column_attrs:
            for fk in prop.columns[0].foreign_keys:
                target = fk.column
                if not _checked_target(target):
                    continue
                if not is_new and not state.attrs[prop.key].history.has_changes():
                    continue
                value = state.dict.get(prop.key)
                if value is not None:
                    wanted[target].add(value)
                    checks.append((prop.key, target, value, organization_id))
        # A parent assigned as an object that is not flushed yet has no id to look up; compare it directly.
        for rel in state.mapper.relationships:
            if rel.direction is not MANYTOONE:
                continue
            parent = state.dict.get(rel.key)
            if parent is None or getattr(parent, "__tablename__", None) in _UNCHECKED_TABLES:
                continue
            parent_organization = getattr(parent, "organization_id", None)
            if parent_organization is not None and parent_organization != organization_id:
                raise CrossOrganizationReference(next(iter(rel.local_columns)).key)

    if not checks:
        return
    _refuse_unless_owned(session, wanted, checks)


def check_values(session, instance, values: dict) -> None:
    """The same rule, run early on values about to be set on `instance`.

    A route that asks something more of the caller (a correction's reason, SRS FR2.46) runs this first, so a link to
    another organization's row, or to no row, is refused as it would be at the flush, before anything else is asked.
    """
    organization_id = getattr(instance, "organization_id", None)
    if organization_id is None:
        return
    wanted = defaultdict(set)
    checks = []
    for prop in inspect(type(instance)).column_attrs:
        value = values.get(prop.key)
        if value is None:
            continue
        for fk in prop.columns[0].foreign_keys:
            if _checked_target(fk.column):
                wanted[fk.column].add(value)
                checks.append((prop.key, fk.column, value, organization_id))
    if checks:
        _refuse_unless_owned(session, wanted, checks)


def _refuse_unless_owned(session, wanted, checks) -> None:
    owner = {}
    with session.no_autoflush:
        for target, ids in wanted.items():
            rows = session.execute(select(target, target.table.c.organization_id).where(target.in_(ids))).all()
            owner.update({(target, key): organization for key, organization in rows})
    for field, target, value, organization_id in checks:
        if owner.get((target, value)) != organization_id:
            raise CrossOrganizationReference(field)
