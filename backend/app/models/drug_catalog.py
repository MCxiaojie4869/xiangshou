from datetime import datetime

from sqlalchemy import DateTime, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class DrugCatalog(Base):
    """Local standard OTC medicine reference catalog for fuzzy matching & 69-barcode caching."""

    __tablename__ = "drug_catalog"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    barcode: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    approval_number: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    category: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    target_group: Mapped[str] = mapped_column(String(20), default="成人通用", nullable=False)
    default_unit: Mapped[str] = mapped_column(String(16), default="盒", nullable=False)
    default_open_shelf_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="SEED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
