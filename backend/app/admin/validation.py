def parse_non_negative_number(data, field):
    """Validate a required non-negative numeric field from a request body.

    Returns (value, None) on success or (None, error_message) on failure.
    Mirrors the manual-validation style used in auth/routes.py and admin/routes.py
    rather than adding a schema library for two fields.
    """
    value = data.get(field)
    if value is None or isinstance(value, bool):
        return None, f"{field} is required"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None, f"{field} must be a number"
    if value < 0:
        return None, f"{field} must not be negative"
    return value, None
