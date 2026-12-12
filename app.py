import click
from flask import Flask
from flask_migrate import Migrate
from config import Config
from extensions import db, bcrypt
from routes import register_blueprints


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    db.init_app(app)
    bcrypt.init_app(app)
    Migrate(app, db)

    register_blueprints(app)
    register_cli_commands(app)

    return app


def sync_database_schema():
    from sqlalchemy import inspect, text

    db.create_all()
    inspector = inspect(db.engine)
    table_names = set(inspector.get_table_names())
    migrations = {
        "organizations": [
            ("status", "VARCHAR(20) NOT NULL DEFAULT 'approved'"),
            ("adviser_name", "VARCHAR(150) NULL"),
            ("contact_email", "VARCHAR(120) NULL"),
            ("contact_phone", "VARCHAR(20) NULL"),
            ("registration_notes", "TEXT NULL"),
            ("proof_document_url", "VARCHAR(255) NULL"),
            ("submitted_at", "DATETIME NULL"),
            ("reviewed_by", "INTEGER NULL"),
            ("reviewed_at", "DATETIME NULL"),
            ("review_remarks", "TEXT NULL"),
        ],
        "announcements": [
            ("status", "VARCHAR(20) NOT NULL DEFAULT 'approved'"),
            ("submitted_at", "DATETIME NULL"),
            ("reviewed_by", "INTEGER NULL"),
            ("reviewed_at", "DATETIME NULL"),
            ("review_remarks", "TEXT NULL"),
        ],
    }

    added = []
    with db.engine.begin() as conn:
        for table, columns in migrations.items():
            if table not in table_names:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table)}
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))
                    added.append(f"{table}.{col_name}")
    return added


def register_cli_commands(app):
    @app.cli.command("create-moderator")
    @click.option("--name", prompt="Full name", help="Moderator full name")
    @click.option("--email", prompt="Email", help="Moderator email address")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True, help="Moderator password")
    def create_moderator_command(name, email, password):
        from services.auth_service import AuthService

        success, result = AuthService.create_moderator(name, email, password)
        if success:
            click.echo(f"Moderator account created for {result.email}.")
        else:
            click.echo(f"Error: {result}", err=True)

    @app.cli.command("sync-db")
    def sync_db_command():
        added = sync_database_schema()
        if added:
            click.echo(f"Added columns: {', '.join(added)}")
        else:
            click.echo("Database schema is up to date.")


app = create_app()

if __name__ == "__main__":
    with app.app_context():
        sync_database_schema()

    app.run(debug=True)
