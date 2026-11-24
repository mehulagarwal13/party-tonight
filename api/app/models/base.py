import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Enum, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core import clock
from app.core.db import Base


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(default=lambda: clock.utcnow())
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: clock.utcnow(), onupdate=lambda: clock.utcnow()
    )


class Entity(Timestamps, Base):
    """Base for tables with a UUID primary key. Tables keyed by another id use Timestamps only."""

    __abstract__ = True
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def str_enum(cls: type[StrEnum]) -> Enum:
    """Store a StrEnum as its string value with a CHECK constraint (SQLite and Postgres)."""
    return Enum(
        cls,
        name=cls.__name__.lower(),
        native_enum=False,
        create_constraint=True,
        length=32,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )
