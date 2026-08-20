from app.extensions import db


class ZoneArea(db.Model):
    __tablename__ = "zone_areas"

    id = db.Column(db.Integer, primary_key=True)
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id"), nullable=False)
    area_code = db.Column(db.String(20), nullable=False, unique=True)

    zone = db.relationship("Zone", back_populates="areas")
