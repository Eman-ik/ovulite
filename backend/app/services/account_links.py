"""Emailed links for an account (SRS FR1.10, FR1.24; migration 057, DEC-153): made, sent, and used once before they expire.

The token is in the address's fragment, which a browser never sends, so no server's log holds it (SEC-15).
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.auth.security import invitation_token_digest
from app.models.account_link import CONFIRM, RESET, AccountLink
from app.models.user import User
from app.services import mailer

RESET_MINUTES = 60   # Appendix F
CONFIRM_HOURS = 24


def send(db: Session, user: User, purpose: str) -> None:
    """Make a link, replacing the open ones of its kind, and email it. Raises mailer.NotSent; the caller commits."""
    now = datetime.now(timezone.utc)
    db.query(AccountLink).filter(AccountLink.user_id == user.user_id, AccountLink.purpose == purpose,
                                 AccountLink.used_at.is_(None)).update({"used_at": now}, synchronize_session=False)
    token = secrets.token_urlsafe(32)
    life = timedelta(minutes=RESET_MINUTES) if purpose == RESET else timedelta(hours=CONFIRM_HOURS)
    db.add(AccountLink(user_id=user.user_id, purpose=purpose, token_digest=invitation_token_digest(token), expires_at=now + life))
    db.flush()
    if purpose == RESET:
        mailer.send(user.email, "Set a new Ovulite password",
                    f"Someone asked to set a new password for the Ovulite account {user.username}.\n\nOpen this link within {RESET_MINUTES} minutes; it works once:\n"
                    f"{mailer.link('/reset-password#' + token)}\n\nIf it was not you, do nothing: the password is unchanged.\n")
    else:
        mailer.send(user.email, "Confirm your email address for Ovulite",
                    f"Confirm this address within {CONFIRM_HOURS} hours, and your request goes to an administrator:\n{mailer.link('/confirm-email#' + token)}\n\n"
                    "If you did not ask for an Ovulite account, do nothing.\n")


def use(db: Session, token: str, purpose: str) -> Optional[User]:
    """The account an open, unexpired link is for, the link spent; None otherwise. The caller commits."""
    now = datetime.now(timezone.utc)
    row = (db.query(AccountLink).filter(AccountLink.token_digest == invitation_token_digest(token), AccountLink.purpose == purpose)
           .with_for_update().first())
    if row is None or row.used_at is not None:
        return None
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires <= now:
        return None
    row.used_at = now
    return db.get(User, row.user_id)


__all__ = ["CONFIRM", "CONFIRM_HOURS", "RESET", "RESET_MINUTES", "send", "use"]
