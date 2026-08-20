from datetime import datetime, timezone


def utcnow():
    """Naive UTC datetime -- safe to store in plain (non-timezone-aware) DateTime columns.
    Using this instead of the deprecated datetime.utcnow() directly."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
