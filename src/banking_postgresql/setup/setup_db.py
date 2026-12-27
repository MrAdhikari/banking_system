"""Initialize the PostgreSQL schema from the project's ordered SQL files.

initialize_database() validates and executes 01_schema.sql through 06_views.sql
in dependency order using one Psycopg connection.  The module is runnable
directly and also provides create_tables() as a backward-compatible wrapper.
It does not run 07_analytics.sql because that file contains read-only exploratory
and diagnostic statements intended for manual execution.
"""

from pathlib import Path
from typing import LiteralString, cast

from psycopg import sql

try:
    from .connection_db import get_connection
except ImportError:
    from banking_postgresql.setup.connection_db import get_connection

SQL_DIR = Path(__file__).resolve().parent.parent.parent.parent / "sql"

SETUP_FILES: tuple[str, ...] = (
    "01_schema.sql",
    "02_constraints.sql",
    "03_indexes.sql",
    "04_functions.sql",
    "05_triggers.sql",
    "06_views.sql",
)


def initialize_database(sql_dir: Path = SQL_DIR) -> None:
    """Execute schema, constraints, indexes, functions, triggers, and views."""
    paths: list[Path] = []
    for filename in SETUP_FILES:
        file_path = sql_dir / filename
        if not file_path.is_file():
            raise FileNotFoundError(f"SQL setup file not found: {file_path}")
        paths.append(file_path)

    with get_connection() as connection, connection.cursor() as cursor:
        for file_path in paths:
            sql_script = file_path.read_text(encoding="utf-8")
            cursor.execute(sql.SQL(cast(LiteralString, sql_script)))
            print(f"Executed {file_path.name}")

    print("Database initialized successfully!")


def create_tables() -> None:
    """Backward-compatible wrapper that runs full database initialization."""
    initialize_database()


if __name__ == "__main__":
    initialize_database()
