from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Batch(Base):
    """Lot-level stock entry tracking shelf-life conversion and FEFO deduction."""

    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    med_id: Mapped[int] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    qty: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    expire_date: Mapped[date] = mapped_column(Date, nullable=False)
    opened_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    open_shelf_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    medicine: Mapped["Medicine"] = relationship(back_populates="batches")
    usage_logs: Mapped[list["UsageLog"]] = relationship(
        back_populates="batch",
        passive_deletes=True,
    )
