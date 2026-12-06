import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Connection, Index, String, UniqueConstraint, event
from sqlalchemy.orm import Mapped, Mapper, mapped_column

from app.core import clock
from app.core.db import Base
from app.models.base import str_enum


class LedgerAccount(StrEnum):
    gateway_in = "gateway_in"  # where guest money comes from (goes negative as money arrives)
    escrow = "escrow"  # guest money we hold for hosts, party not yet released
    host_payable = "host_payable"  # released to a host, not yet sent
    platform_revenue = "platform_revenue"  # our service fee and commission
    platform_promo = "platform_promo"  # discounts we fund (goes negative: money we add)
    refunds_out = "refunds_out"  # sent back to guests
    chargebacks_out = "chargebacks_out"  # taken back by a guest's bank
    gateway_out = "gateway_out"  # sent to hosts
    tds_withheld = "tds_withheld"  # section 194-O tax kept back from hosts


class LedgerEntry(Base):
    """One line of an append-only, double-entry-lite ledger. The signed lines of one source add
    up to zero. The unique key (source_type, source_id, line) makes posting idempotent."""

    __tablename__ = "ledger_entries"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account: Mapped[LedgerAccount] = mapped_column(str_enum(LedgerAccount))
    amount_paise: Mapped[int]  # signed
    source_type: Mapped[str] = mapped_column(String(24))
    source_id: Mapped[uuid.UUID]
    line: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(default=lambda: clock.utcnow())

    __table_args__ = (
        UniqueConstraint("source_type", "source_id", "line", name="one_line_per_source"),
        Index("ix_ledger_entries_account", "account"),
    )


@event.listens_for(LedgerEntry, "before_update")
@event.listens_for(LedgerEntry, "before_delete")
def _append_only(_mapper: Mapper[Any], _conn: Connection, _row: LedgerEntry) -> None:
    raise RuntimeError("The ledger is append-only: post a correcting entry instead.")
