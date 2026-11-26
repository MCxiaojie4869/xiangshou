from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Family(Base):
    """Household medicine cabinet workspace shared by family members."""

    __tablename__ = "families"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    invite_code: Mapped[str] = mapped_column(String(6), unique=True, index=True, nullable=False)
    warning_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    users: Mapped[list["User"]] = relationship(back_populates="family")
    medicines: Mapped[list["Medicine"]] = relationship(back_populates="family")
    usage_logs: Mapped[list["UsageLog"]] = relationship(back_populates="family")
