"""Parameterized query execution helpers for Psycopg 3."""

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg
from psycopg.rows import dict_row

Params = Sequence[Any] | Mapping[str, Any] | None


def fetch_one(
    conn: psycopg.Connection,
    query: str,
    params: Params = None,
) -> dict[str, Any] | None:
    """Execute a parameterized query and return one row as a dict, or None."""
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()


def fetch_all(
    conn: psycopg.Connection,
    query: str,
    params: Params = None,
) -> list[dict[str, Any]]:
    """Execute a parameterized query and return all rows as dicts."""
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, params)
        return cursor.fetchall()


def execute(
    conn: psycopg.Connection,
    query: str,
    params: Params = None,
) -> int:
    """Execute a parameterized statement and return affected row count."""
    with conn.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.rowcount
