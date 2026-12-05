from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import Timestamps


class JobStatus(Timestamps, Base):
    """The last sign of life of each background job, so the admin can see when one has stopped
    (the worker is down, or a job fails every time) instead of finding out from a customer."""

    __tablename__ = "job_status"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)  # "mailer.send_due"
    every_seconds: Mapped[float]
    last_ok_at: Mapped[datetime | None] = mapped_column(default=None)
    last_error_at: Mapped[datetime | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(String(300), default=None)
    runs: Mapped[int] = mapped_column(default=0)
    failures: Mapped[int] = mapped_column(default=0)
