from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, event
from sqlalchemy.orm import Mapped, Session, declared_attr, mapped_column, with_loader_criteria


class OrganizationScopedMixin:
    """Mixin for rows that belong to a single organization."""

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.organization_id"),
        nullable=False,
        index=True,
    )


class DeactivatableMixin:
    """A record that history refers to (an animal, a protocol): deactivated, never deleted (SRS FR2.13, DR-12)."""

    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


# SRS FR2.27 (the Must gaps, step 21): an animal's life status, apart from `active` (a record deactivated because it
# was entered in error). The rules live in app/services/animal_status.py.
ANIMAL_STATUSES = ("Active", "Sold or moved", "Died", "Culled")


class AnimalStatusMixin:
    """Active, Sold or moved, Died or Culled, with the date and the reason (SRS FR2.27, migration 038).

    Set only through ``animal_status.change()``, which keeps every change in ``animal_status_changes``. An animal that
    is not Active cannot be scheduled from its status date on; everything recorded before stays as it is.
    """

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active", server_default="Active")
    status_date: Mapped[Optional[date]] = mapped_column(Date)
    status_reason: Mapped[Optional[str]] = mapped_column(Text)


def animal_status_checks(table: str) -> tuple:
    """The two CHECKs migration 038 adds to `table`: a known status, and a date and reason for every one but Active.

    Written as a CASE: a CHECK passes on NULL, so `status_date IS NOT NULL` alone would not hold the rule."""
    known = ", ".join(f"'{s}'" for s in ANIMAL_STATUSES)
    return (
        CheckConstraint(f"status IN ({known})", name=f"ck_{table}_status"),
        CheckConstraint("(CASE WHEN status = 'Active' THEN 1 WHEN status_date IS NOT NULL AND status_reason IS NOT "
                        "NULL THEN 1 ELSE 0 END) = 1", name=f"ck_{table}_status_dated"),
    )


class VersionedMixin:
    """A record people edit (SRS REL-8, migration 028, DEC-100): every change raises its version.

    An editor sends the version it read (``app/services/versions.py``); a save over a newer version is refused with who
    changed the record and when, so no update is lost. The version is also the mapper's ``version_id_col``: of two saves
    that read the same version at the same moment, the database takes one and the other fails (``StaleDataError``,
    answered 409). Accounts are not versioned: every sign-in updates them.
    """

    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")

    @declared_attr.directive
    def __mapper_args__(cls) -> dict:
        return {"version_id_col": cls.__table__.c.version}


class VoidableMixin:
    """A clinical record entered in error: voided with a reason, never deleted (SRS FR2.47, DR-12, DR-34; migration 026).

    A voided record is left out of every query by ``_hide_voided`` below, so no list, statistic, export or check counts
    it. Administrators read it with the execution option ``include_voided`` (``GET /admin/voided``, a detail page with
    ``include_voided=true``), and the audit trail records the void. The importer reads with it too, so a voided record
    is never imported again.
    """

    voided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[Optional[str]] = mapped_column(Text)

    @declared_attr
    def voided_by_user_id(cls) -> Mapped[Optional[int]]:
        return mapped_column(ForeignKey("users.user_id"))

    @property
    def voided(self) -> bool:
        return self.voided_at is not None


@event.listens_for(Session, "do_orm_execute")
def _hide_voided(execute_state):
    """Leave voided records out of every ORM read, unless the read or the session asks for them."""
    if (
        execute_state.is_select
        and not execute_state.is_column_load
        and not execute_state.is_relationship_load
        and not execute_state.execution_options.get("include_voided", False)
        and not execute_state.session.info.get("include_voided", False)
    ):
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(VoidableMixin, lambda cls: cls.voided_at.is_(None), include_aliases=True)
        )
