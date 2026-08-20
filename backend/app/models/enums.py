import enum


class RoleEnum(str, enum.Enum):
    customer = "customer"
    agent = "agent"
    admin = "admin"


class OrderTypeEnum(str, enum.Enum):
    B2B = "B2B"
    B2C = "B2C"


class PaymentTypeEnum(str, enum.Enum):
    prepaid = "prepaid"
    cod = "cod"


class ZoneRelationEnum(str, enum.Enum):
    intra = "intra"
    inter = "inter"


class SurchargeTypeEnum(str, enum.Enum):
    flat = "flat"
    percentage = "percentage"


class OrderStatusEnum(str, enum.Enum):
    created = "created"
    picked_up = "picked_up"
    in_transit = "in_transit"
    out_for_delivery = "out_for_delivery"
    delivered = "delivered"
    failed = "failed"


class ChannelEnum(str, enum.Enum):
    email = "email"
    sms = "sms"


class NotificationStatusEnum(str, enum.Enum):
    sent = "sent"
    failed = "failed"
