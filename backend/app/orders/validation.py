from app.models.enums import OrderTypeEnum, PaymentTypeEnum

REQUIRED_FIELDS = [
    "order_type", "payment_type",
    "pickup_address", "pickup_area_code",
    "drop_address", "drop_area_code",
    "length_cm", "breadth_cm", "height_cm", "actual_weight_kg",
]
NUMERIC_FIELDS = ["length_cm", "breadth_cm", "height_cm", "actual_weight_kg"]
TEXT_FIELDS = ["pickup_address", "drop_address", "pickup_area_code", "drop_area_code"]


def validate_order_payload(data):
    """Shared by /orders/quote and /orders (confirm) so the two endpoints can
    never validate differently -- if this changes, both endpoints change with it.

    Returns (clean_dict, None) on success or (None, error_message) on failure,
    the same (value, error) tuple convention as
    app.admin.validation.parse_non_negative_number.

    `clean_dict["order_type"]` / `["payment_type"]` come back as the actual
    Enum members (OrderTypeEnum / PaymentTypeEnum), not raw strings -- ready
    to hand straight to a RateCard query or an Order(...) constructor, same
    as app/admin/routes.py does with RoleEnum(role_str).
    """
    if not isinstance(data, dict):
        return None, "request body must be a JSON object"

    missing = [f for f in REQUIRED_FIELDS if data.get(f) in (None, "")]
    if missing:
        verb = "is" if len(missing) == 1 else "are"
        return None, f"{', '.join(missing)} {verb} required"

    try:
        order_type = OrderTypeEnum(data["order_type"])
    except ValueError:
        return None, "order_type must be 'B2B' or 'B2C'"

    try:
        payment_type = PaymentTypeEnum(data["payment_type"])
    except ValueError:
        return None, "payment_type must be 'prepaid' or 'cod'"

    cleaned = {"order_type": order_type, "payment_type": payment_type}

    for field in NUMERIC_FIELDS:
        try:
            value = float(data[field])
        except (TypeError, ValueError):
            return None, f"{field} must be a number"
        if value <= 0:
            return None, f"{field} must be greater than 0"
        cleaned[field] = value

    for field in TEXT_FIELDS:
        value = str(data[field]).strip()
        if not value:
            return None, f"{field} is required"
        cleaned[field] = value

    return cleaned, None
