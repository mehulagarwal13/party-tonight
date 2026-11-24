from datetime import UTC, datetime


def utcnow() -> datetime:
    """The only way code reads the time, so tests can freeze it.

    Call it as `clock.utcnow()` (import the module, not the function) so a patch applies everywhere.
    """
    return datetime.now(UTC)
