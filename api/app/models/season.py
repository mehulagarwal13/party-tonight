import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class SeasonPrize(Entity):
    """A city season's winner: top 3 on a city's monthly leaderboard. One row per place, so a
    month is paid once however often the job runs; also the record of past winners."""

    __tablename__ = "season_prizes"
    month: Mapped[str] = mapped_column(String(7))  # "2026-12", India's calendar
    city: Mapped[str] = mapped_column(String(60))  # lowercase, as the board compares it
    rank: Mapped[int]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    points: Mapped[int]
    prize_paise: Mapped[int]

    __table_args__ = (
        UniqueConstraint("month", "city", "rank", name="one_per_place"),
        UniqueConstraint("month", "city", "user_id", name="one_place_each"),
    )
