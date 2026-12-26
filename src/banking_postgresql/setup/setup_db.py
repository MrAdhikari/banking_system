"""Database initialization script that executes sql/01_schema.sql."""

from pathlib import Path
from typing import LiteralString, cast

from psycopg import sql

try:
    from .connection_db import get_connection
except ImportError:
    from banking_postgresql.setup.connection_db import get_connection

SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent.parent / "sql" / "01_schema.sql"


def create_tables() -> None:
    """Execute sql/01_schema.sql to create application tables."""
    if not SCHEMA_PATH.is_file():
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")

    sql_script = SCHEMA_PATH.read_text(encoding="utf-8")

    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(sql.SQL(cast(LiteralString, sql_script)))

    print("Database tables created successfully!")


if __name__ == "__main__":
    create_tables()
