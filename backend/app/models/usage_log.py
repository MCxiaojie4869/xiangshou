from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class UsageLog(Base):
    """Inventory movement and expiry-discard ledger."""

    __tablename__ = "usage_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True, nullable=False)
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("batches.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    patient_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("health_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    patient_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    action_type: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    delta: Mapped[float] = mapped_column(Float, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, default=datetime.now, nullable=False)

    family: Mapped["Family"] = relationship(back_populates="usage_logs")
    batch: Mapped["Batch | None"] = relationship(back_populates="usage_logs")
    user: Mapped["User"] = relationship(back_populates="usage_logs")
