from decimal import Decimal

from app.extensions import db
from app.models import ZoneArea, RateCard, CODSurchargeConfig
from app.models.enums import ZoneRelationEnum, PaymentTypeEnum, SurchargeTypeEnum
from app.errors import PricingError

VOLUMETRIC_DIVISOR = 5000


def compute_volumetric_weight(length_cm, breadth_cm, height_cm):
    return (length_cm * breadth_cm * height_cm) / VOLUMETRIC_DIVISOR


def compute_billed_weight(actual_weight_kg, volumetric_weight_kg):
    return max(actual_weight_kg, volumetric_weight_kg)


def resolve_zone(area_code, field_label):
    """Returns (zone_id, None) or (None, error_message) -- same tuple
    convention as app.admin.validation.parse_non_negative_number."""
    zone_area = ZoneArea.query.filter_by(area_code=area_code).first()
    if zone_area is None:
        return None, f"{field_label} '{area_code}' is not a serviceable area"
    return zone_area.zone_id, None


def get_rate_card(order_type, zone_relation):
    rate = RateCard.query.filter_by(order_type=order_type, zone_relation=zone_relation).first()
    if rate is None:
        return None, (
            f"no rate card configured for order_type={order_type.value}, "
            f"zone_relation={zone_relation.value} -- an admin needs to set "
            f"base_charge/rate_per_kg via PUT /api/admin/rate-cards/<id> "
            f"(run `flask seed-pricing` first if the row doesn't exist yet)"
        )
    return rate, None


def get_cod_config(order_type):
    cfg = db.session.get(CODSurchargeConfig, order_type)
    if cfg is None:
        return None, (
            f"no COD surcharge configured for order_type={order_type.value} "
            f"-- run `flask seed-pricing` first"
        )
    return cfg, None


def compute_cod_surcharge(base_charge, cfg):
    if cfg.surcharge_type == SurchargeTypeEnum.flat:
        return cfg.value
    return base_charge * cfg.value / Decimal("100")


def price_order(clean):
    """clean is the dict returned by app.orders.validation.validate_order_payload.

    Used by both /orders/quote and /orders (confirm) -- the one place price
    actually gets computed, so the two endpoints can't drift apart and a
    client-sent price is never even looked at, let alone trusted.

    Raises PricingError (app/errors.py) for business-rule failures; handled
    globally there, same as every other error type in this app.
    """
    pickup_zone_id, err = resolve_zone(clean["pickup_area_code"], "pickup_area_code")
    if err:
        raise PricingError(err, status_code=422)
    drop_zone_id, err = resolve_zone(clean["drop_area_code"], "drop_area_code")
    if err:
        raise PricingError(err, status_code=422)

    volumetric_weight = compute_volumetric_weight(
        clean["length_cm"], clean["breadth_cm"], clean["height_cm"]
    )
    billed_weight = compute_billed_weight(clean["actual_weight_kg"], volumetric_weight)

    zone_relation = ZoneRelationEnum.intra if pickup_zone_id == drop_zone_id else ZoneRelationEnum.inter
    rate, err = get_rate_card(clean["order_type"], zone_relation)
    if err:
        raise PricingError(err, status_code=500)

    # base_charge/rate_per_kg are Numeric(10,2) -> Decimal. billed_weight is a
    # plain float from JSON input, so it's routed through str() before being
    # promoted to Decimal -- Decimal(float) directly would drag in float
    # binary-representation noise (e.g. Decimal(2.675) != Decimal("2.675")).
    base_charge = rate.base_charge + Decimal(str(billed_weight)) * rate.rate_per_kg

    cod_surcharge = Decimal("0")
    if clean["payment_type"] == PaymentTypeEnum.cod:
        cfg, err = get_cod_config(clean["order_type"])
        if err:
            raise PricingError(err, status_code=500)
        cod_surcharge = compute_cod_surcharge(base_charge, cfg)

    base_charge = base_charge.quantize(Decimal("0.01"))
    cod_surcharge = cod_surcharge.quantize(Decimal("0.01"))
    total_charge = (base_charge + cod_surcharge).quantize(Decimal("0.01"))

    return {
        "pickup_zone_id": pickup_zone_id,
        "drop_zone_id": drop_zone_id,
        "zone_relation": zone_relation.value,
        "volumetric_weight_kg": round(volumetric_weight, 2),
        "billed_weight_kg": round(billed_weight, 2),
        "base_charge": base_charge,
        "cod_surcharge": cod_surcharge,
        "total_charge": total_charge,
    }
