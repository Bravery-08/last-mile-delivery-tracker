from datetime import datetime, timezone


def utcnow():
    """Naive UTC datetime -- safe to store in plain (non-timezone-aware) DateTime columns.
    Using this instead of the deprecated datetime.utcnow() directly."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today():
    """UTC calendar date -- consistent with utcnow() rather than the server's
    local system date. Used by phase 6's reschedule-date validation
    (requested_new_date must fall after this)."""
    return utcnow().date()
