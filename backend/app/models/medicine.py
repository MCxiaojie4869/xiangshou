from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Medicine(Base):
    """Master medicine profile decoupled from specific batch lots."""

    __tablename__ = "medicines"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    approval_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    location: Mapped[str] = mapped_column(String(50), nullable=False)
    target_group: Mapped[str] = mapped_column(String(20), default="成人通用", nullable=False)
    min_stock: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_annotations: Mapped[str | None] = mapped_column(Text, nullable=True)
    leaflet_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    family: Mapped["Family"] = relationship(back_populates="medicines")
    batches: Mapped[list["Batch"]] = relationship(
        back_populates="medicine",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
