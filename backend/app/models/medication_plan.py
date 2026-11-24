from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class MedicationPlan(Base):
    """Recurring daily/scheduled medication reminder plan for a family or member."""

    __tablename__ = "medication_plans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    med_id: Mapped[int] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("health_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    patient_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    dose_amount: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    dose_unit: Mapped[str] = mapped_column(String(20), default="片", nullable=False)
    time_slot: Mapped[str] = mapped_column(String(20), default="08:00", nullable=False)
    frequency: Mapped[str] = mapped_column(String(30), default="每日一次", nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    medicine: Mapped["Medicine"] = relationship()
    patient_profile: Mapped["HealthProfile | None"] = relationship()
    checkins: Mapped[list["MedicationCheckin"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class MedicationCheckin(Base):
    """Daily check-in ledger entry for a medication plan (at most once per day)."""

    __tablename__ = "medication_checkins"
    __table_args__ = (
        UniqueConstraint("plan_id", "checkin_date", name="uq_plan_checkin_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("medication_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    checkin_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    deducted_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    plan: Mapped["MedicationPlan"] = relationship(back_populates="checkins")
    user: Mapped["User | None"] = relationship()
