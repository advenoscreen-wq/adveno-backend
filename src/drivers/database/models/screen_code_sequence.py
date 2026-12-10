"""Atomic prefix counters used to generate unique readable screen codes."""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from drivers.database.models.base import Base


class ScreenCodeSequenceModel(Base):
    __tablename__ = "screen_code_sequences"

    prefix: Mapped[str] = mapped_column(String(3), primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False)


__all__ = ["ScreenCodeSequenceModel"]
