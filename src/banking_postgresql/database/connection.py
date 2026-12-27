"""Provide PostgreSQL connection, transaction, URL, and engine helpers.

This module wraps setup.connection_db for application use, optionally enabling
dictionary-shaped rows.  transaction() manages connection lifecycle and commit or
rollback behavior; get_database_url() builds a credential-escaped SQLAlchemy
Psycopg URL, and create_db_engine() creates a pre-ping-enabled engine.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import quote_plus

import psycopg
from psycopg.rows import dict_row
from sqlalchemy import Engine, create_engine

from banking_postgresql.setup.connection_db import (
    get_connection as _base_get_connection,
)


def get_connection(*, use_dict_row: bool = False) -> psycopg.Connection:
    """Create and return a Psycopg 3 connection.

    When ``use_dict_row`` is True, cursors created from this connection return
    dictionaries keyed by column name.
    """
    conn = _base_get_connection()
    if use_dict_row:
        conn.row_factory = dict_row  # type: ignore[assignment]
    return conn


@contextmanager
def transaction(
    conn: psycopg.Connection | None = None,
    *,
    isolation_level: psycopg.IsolationLevel | None = None,
) -> Iterator[psycopg.Connection]:
    """Run work inside a PostgreSQL transaction context.

    If ``conn`` is supplied, a nested transaction / savepoint is used and the
    caller retains ownership of the connection. Otherwise a new connection is
    opened, committed on clean exit, rolled back on error, and closed.
    """
    if conn is not None:
        if isolation_level is not None and conn.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
            conn.isolation_level = isolation_level
        with conn.transaction():
            yield conn
        return

    with get_connection() as managed_conn:
        if isolation_level is not None:
            managed_conn.isolation_level = isolation_level
        with managed_conn.transaction():
            yield managed_conn


def get_database_url() -> str:
    """Build a SQLAlchemy PostgreSQL URL using the Psycopg 3 driver."""
    dbname = os.getenv("POSTGRES_DB")
    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")

    missing = [
        name
        for name, value in (
            ("POSTGRES_DB", dbname),
            ("POSTGRES_USER", user),
            ("POSTGRES_PASSWORD", password),
        )
        if not value
    ]
    if missing:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing)}"
        )

    assert user is not None and password is not None and dbname is not None
    encoded_user = quote_plus(user)
    encoded_password = quote_plus(password)
    return (
        f"postgresql+psycopg://{encoded_user}:{encoded_password}"
        f"@{host}:{port}/{dbname}"
    )


def create_db_engine(**kwargs: object) -> Engine:
    """Create a SQLAlchemy Engine configured for PostgreSQL via Psycopg 3."""
    return create_engine(get_database_url(), pool_pre_ping=True, **kwargs)
