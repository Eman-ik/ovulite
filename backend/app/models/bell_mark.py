"""What each person has cleared from the bell, or marked seen (the review's item 15, DEC-190, migration 071).

One row per account: the keys of the alerts, checks and order steps cleared, and the counts cleared, as the bell's
"Clear notifications" and "Seen" leave them. Kept on the server so they follow the person to another computer; until
then they were kept only in the browser. Not audited: it is the person's own view of the bell, not a record, and an audit
entry on every clear would also end the orders' steps cache (`order_handoffs`) each time.
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class BellMark(OrganizationScopedMixin, Base):
    __tablename__ = "bell_marks"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    marks: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(),
                                                 onupdate=func.now())
