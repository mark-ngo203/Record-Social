from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, create_engine, pool

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.core.config import config as app_config
from app.db.database import Base

alembic_config = context.config

# Only the `alembic` command line sets cmd_opts. When migrations are run from Python
# (tests, app.db.reset) leave the caller's logging setup alone.
if alembic_config.cmd_opts is not None and alembic_config.config_file_name is not None:
    fileConfig(alembic_config.config_file_name, disable_existing_loggers=False)


def _migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (`alembic upgrade head --sql`)."""
    context.configure(
        url=app_config.DB_URL,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Migrate the caller's connection if one was passed in, otherwise the configured database."""
    connection = alembic_config.attributes.get("connection")
    if connection is not None:
        _migrate(connection)
        return

    engine = create_engine(app_config.DB_URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        _migrate(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
