from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.organization_id")
    )
    username: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(String(50))
    full_name: Mapped[Optional[str]] = mapped_column(String(200))
    email: Mapped[Optional[str]] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    # SRS FR2.26 (migration 046): a member of staff an administrator lets import files.
    data_manager: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_login: Mapped[Optional[datetime]] = mapped_column()
    # Sign-in lockout (SRS FR1.6) and the forced password change after an administrator's reset (FR1.10).
    # Migration 019_account_security.
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false", default=False)
    # A prospective client's sign-up (SRS FR1.12, migration 030): the contact and the reason the approval queue shows.
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    business_name: Mapped[Optional[str]] = mapped_column(String(200))  # the farm or business
    signup_reason: Mapped[Optional[str]] = mapped_column(Text)
    organization = relationship("Organization", back_populates="users")
    memberships = relationship("OrganizationMembership", back_populates="user",
                               foreign_keys="OrganizationMembership.user_id")

    def locked_at(self, now: datetime) -> bool:
        """Whether a sign-in lock is still running at `now`. SQLite returns naive datetimes, read as UTC."""
        until = self.locked_until
        if until is None:
            return False
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        return until > now

    @property
    def approval_status(self) -> str:
        """"pending" while a self sign-up waits for an administrator, "rejected" if one refused it, else "approved".

        Read from the user's membership of its own organization (organization_memberships.status), so it needs no
        column of its own. Accounts an administrator created have no pending membership and count as approved.
        """
        for membership in self.memberships:
            if membership.organization_id == self.organization_id and membership.status in ("pending", "rejected"):
                return membership.status
        return "approved"

    @property
    def approval_note(self) -> Optional[str]:
        """The note an administrator gave on approving or refusing this sign-up (SRS FR1.18, migration 045)."""
        for membership in self.memberships:
            if membership.organization_id == self.organization_id and membership.decided_at is not None:
                return membership.decision_note
        return None

    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'veterinarian', 'embryologist', 'viewer', 'et team', "
            "'organization_admin', 'researcher')",
            name="ck_users_role",
        ),
    )


# SRS FR1.11 (migration 045): one account per email address, whatever its letter case.
Index("uq_users_email_lower", func.lower(User.email), unique=True,
      postgresql_where=User.email.isnot(None), sqlite_where=User.email.isnot(None))
