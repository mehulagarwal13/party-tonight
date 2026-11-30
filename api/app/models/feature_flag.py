from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class FeatureFlag(Entity):
    """A switch for a feature: turn it off in a minute, or open it to a share of people."""

    __tablename__ = "feature_flags"
    key: Mapped[str] = mapped_column(String(40), unique=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    rollout_percent: Mapped[int] = mapped_column(default=100)  # of signed-in people
    note: Mapped[str] = mapped_column(String(200), default="")
    __table_args__ = (CheckConstraint("rollout_percent BETWEEN 0 AND 100", name="percent"),)
