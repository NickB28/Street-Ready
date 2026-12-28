"""Alembic environment. The database URL comes from SENDLAH_DATABASE_URL, nowhere else."""

from logging.config import fileConfig

from alembic import context
from sendlah_pg.db import database_url_from_env, normalise_url
from sendlah_pg.orm import Base
from sqlalchemy import create_engine, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    url = database_url_from_env()
    if url is None:
        raise SystemExit("Set SENDLAH_DATABASE_URL first (see README), then run alembic again.")
    return normalise_url(url)


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(get_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
