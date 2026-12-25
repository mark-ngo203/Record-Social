"""Development only: delete everything in the database and rebuild it from the migrations.

    uv run -m app.db.reset          # asks before deleting
    uv run -m app.db.reset --yes    # doesn't ask
"""
import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import Connection, Engine, text

from app.core.config import config
from app.db.database import engine as app_engine

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def alembic_config(connection: Connection) -> AlembicConfig:
    """Alembic settings that run migrations on an already open connection."""
    alembic_cfg = AlembicConfig(str(ALEMBIC_INI))
    alembic_cfg.attributes["connection"] = connection
    return alembic_cfg


def reset_db(engine: Engine) -> None:
    """Drop every table and re-run all migrations, in one transaction so a failure changes nothing."""
    with engine.begin() as connection:
        # Dropping the schema also removes tables that no longer have a model.
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
        command.upgrade(alembic_config(connection), "head")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Delete all data and rebuild the tables (development only).")
    parser.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    args = parser.parse_args(argv)

    if config.APP_ENV != "development":
        print("Refusing to reset: this only runs with APP_ENV=development.", file=sys.stderr)
        return 1

    target = f"{app_engine.url.database} on {app_engine.url.host}:{app_engine.url.port}"
    if not args.yes and input(f"Delete ALL data in {target}? [y/N] ").strip().lower() != "y":
        print("Cancelled, nothing was changed.")
        return 1

    reset_db(app_engine)
    print(f"Reset {target}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
