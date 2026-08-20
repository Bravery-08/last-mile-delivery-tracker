import click

from app.extensions import db, bcrypt
from app.models import User
from app.models.enums import RoleEnum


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
