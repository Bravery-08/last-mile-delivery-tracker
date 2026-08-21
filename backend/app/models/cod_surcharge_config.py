from app.extensions import db
from app.models.enums import OrderTypeEnum, SurchargeTypeEnum


class CODSurchargeConfig(db.Model):
    __tablename__ = "cod_surcharge_config"

    order_type = db.Column(db.Enum(OrderTypeEnum, name="order_type_enum"), primary_key=True)
    surcharge_type = db.Column(db.Enum(SurchargeTypeEnum, name="surcharge_type_enum"), nullable=False)
    value = db.Column(db.Numeric(10, 2), nullable=False)

    def to_dict(self):
        return {
            "order_type": self.order_type.value,
            "surcharge_type": self.surcharge_type.value,
            "value": float(self.value),
        }
