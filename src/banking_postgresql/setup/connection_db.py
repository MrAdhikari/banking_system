"""Load local database settings and create Psycopg 3 connections.

This module reads POSTGRES_* variables from the project .env file, validates
required values and the port, and exposes get_connection() for setup scripts
and application services.  Connections use the environment-specific database
rather than embedding credentials in source code.
"""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent.parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def get_connection() -> psycopg.Connection:
    """
    Create and return a PostgreSQL connection using environment variables.
    """

    dbname = os.getenv("POSTGRES_DB")
    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port_str = os.getenv("POSTGRES_PORT", "5432")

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

    try:
        port = int(port_str)
    except ValueError as error:
        raise ValueError(
            f"Invalid POSTGRES_PORT value: {port_str!r}"
        ) from error

    return psycopg.connect(
        dbname=dbname,
        user=user,
        password=password,
        host=host,
        port=port,
    )


if __name__ == "__main__":
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1;")
        print("PostgreSQL connection successful!")
