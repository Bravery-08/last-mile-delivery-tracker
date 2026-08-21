import click

from app.extensions import db, bcrypt
from app.models import User, RateCard, CODSurchargeConfig
from app.models.enums import RoleEnum, OrderTypeEnum, ZoneRelationEnum, SurchargeTypeEnum


def register_cli(app):
    @app.cli.command("seed-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def seed_admin(name, email, password):
        """Create the first admin account. Safe to re-run -- skips if an admin already exists."""
        email = email.strip().lower()
        if User.query.filter_by(role=RoleEnum.admin).first():
            click.echo("An admin already exists -- skipping.")
            return
        if User.query.filter_by(email=email).first():
            click.echo("That email is already registered.")
            return

        admin = User(
            name=name,
            email=email,
            password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
            role=RoleEnum.admin,
        )
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Admin created: {email}")

    @app.cli.command("seed-pricing")
    def seed_pricing():
        """Seed the 4 rate-card rows and 2 COD config rows with zeroed placeholders.

        Safe to re-run -- skips any row that already exists, so it never overwrites
        values an admin has since configured. Phase 3's pricing engine reads these
        tables directly, so this needs to run before quote/confirm can be tested.
        """
        combos = [
            (OrderTypeEnum.B2B, ZoneRelationEnum.intra),
            (OrderTypeEnum.B2B, ZoneRelationEnum.inter),
            (OrderTypeEnum.B2C, ZoneRelationEnum.intra),
            (OrderTypeEnum.B2C, ZoneRelationEnum.inter),
        ]
        created = 0
        for order_type, relation in combos:
            exists = RateCard.query.filter_by(order_type=order_type, zone_relation=relation).first()
            if not exists:
                db.session.add(RateCard(
                    order_type=order_type, zone_relation=relation,
                    base_charge=0, rate_per_kg=0,
                ))
                created += 1

        for order_type in (OrderTypeEnum.B2B, OrderTypeEnum.B2C):
            if not db.session.get(CODSurchargeConfig, order_type):
                db.session.add(CODSurchargeConfig(
                    order_type=order_type, surcharge_type=SurchargeTypeEnum.flat, value=0,
                ))
                created += 1

        db.session.commit()
        click.echo(f"Seeded {created} pricing row(s) (rate cards + COD config).")
