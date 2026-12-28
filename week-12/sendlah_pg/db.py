"""The database connection. The URL comes from the environment and is never written down here."""

import os

from sqlalchemy import Engine, create_engine

DATABASE_URL_VARIABLE = "SENDLAH_DATABASE_URL"


def database_url_from_env() -> str | None:
    url = os.environ.get(DATABASE_URL_VARIABLE, "").strip()
    return url or None


def normalise_url(url: str) -> str:
    """Accept the usual postgresql:// form and use the psycopg 3 driver for it."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def make_engine(url: str) -> Engine:
    """One Engine for the whole app. It keeps a pool of connections."""
    return create_engine(normalise_url(url), pool_pre_ping=True)
