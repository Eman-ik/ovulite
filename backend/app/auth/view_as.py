"""An administrator opens the application as another role, read-only (SRS FR1.26, DEC-82; DEC-153).

The browser sends the role with every request (X-Ovulite-View-As). The request's person is then a copy of the administrator's account with
that role, belonging to no session, so every route answers exactly as it answers that role. Nothing can be changed: a request
that writes is refused, and a flush that would change a record is refused too (an audit entry excepted). Starting and ending are
audited under the administrator's own name (POST /auth/view-as).
"""
from fastapi import HTTPException, Request
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.models.user import User

HEADER = "X-Ovulite-View-As"
ROLES = ("embryologist", "veterinarian", "researcher", "viewer")
READS = ("GET", "HEAD", "OPTIONS")
KEEPS_WORKING = ("/auth/logout", "/auth/view-as")  # signing out, and ending the view
CHANGES_NOTHING = "You are viewing as another role: nothing can be changed (FR1.26). Stop viewing first."


def person(user: User, request: Request, db: Session, admin_roles: tuple) -> User:
    """The account this request acts as: the user's own, or a copy with the role an administrator views as."""
    db.info.pop("viewing_as", None)
    role = request.headers.get(HEADER)
    if not role or request.url.path.endswith(KEEPS_WORKING):
        return user
    if user.role not in admin_roles:
        raise HTTPException(403, "Only an administrator views the application as another role (FR1.26).")
    if role not in ROLES:
        raise HTTPException(422, f"View as one of: {', '.join(ROLES)}.")
    if request.method not in READS:
        raise HTTPException(403, CHANGES_NOTHING)
    db.info["viewing_as"] = role
    shown = User()
    for attribute in inspect(User).column_attrs:
        set_committed_value(shown, attribute.key, getattr(user, attribute.key))
    for relationship in ("organization", "memberships"):
        set_committed_value(shown, relationship, getattr(user, relationship))
    set_committed_value(shown, "role", role)
    set_committed_value(shown, "data_manager", False)
    shown.viewing_as = role
    return shown


@event.listens_for(Session, "before_flush")
def _nothing_is_changed_while_viewing(session, _flush_context, _instances):
    if not session.info.get("viewing_as"):
        return
    from app.models.audit_event import AuditEvent

    changed = [x for x in session.new if not isinstance(x, AuditEvent)] + list(session.deleted) + [x for x in session.dirty if session.is_modified(x)]
    if changed:
        raise HTTPException(403, CHANGES_NOTHING)
