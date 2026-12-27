"""Configure PostgreSQL integration-test fixtures and database isolation.

This module initializes the schema before tests, supplies environment-created
connections and reference-data fixtures, and truncates transaction data between
tests.  Its fixtures keep customers, branches, account types, accounts, and
financial operations independently reusable across the test modules.
"""

from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from banking_postgresql.accounts import (
    create_account,
    create_account_type,
    create_branch,
)
from banking_postgresql.customers import create_customer
from banking_postgresql.database import get_connection
from banking_postgresql.setup.setup_db import initialize_database


def _truncate_all(conn: psycopg.Connection) -> None:
    with conn.cursor() as cursor:
        cursor.execute(
            """
            TRUNCATE TABLE
                account_entries,
                transactions,
                accounts,
                account_types,
                branches,
                customers,
                audit_logs
            RESTART IDENTITY CASCADE
            """
        )
    conn.commit()


@pytest.fixture(scope="session", autouse=True)
def _ensure_schema() -> None:
    """Initialize all SQL schema objects once per test session."""
    initialize_database()


@pytest.fixture()
def db_conn() -> Iterator[psycopg.Connection]:
    """Provide a clean PostgreSQL connection with truncated tables per test."""
    with get_connection() as conn:
        _truncate_all(conn)
        try:
            yield conn
        finally:
            conn.rollback()
            _truncate_all(conn)


@pytest.fixture()
def branch(db_conn: psycopg.Connection) -> dict[str, Any]:
    return create_branch(db_conn, "Kathmandu Main", "KTM-001", "Durbar Marg, Kathmandu")


@pytest.fixture()
def savings_type(db_conn: psycopg.Connection) -> dict[str, Any]:
    return create_account_type(db_conn, "savings", Decimal("500.00"))


@pytest.fixture()
def current_type(db_conn: psycopg.Connection) -> dict[str, Any]:
    return create_account_type(db_conn, "current", Decimal("0.00"))


@pytest.fixture()
def customer(db_conn: psycopg.Connection) -> dict[str, Any]:
    return create_customer(
        db_conn,
        "Aarav Sharma",
        "aarav@example.com",
        phone="+977-9841000001",
        address="Lalitpur, Nepal",
    )


@pytest.fixture()
def make_account(
    db_conn: psycopg.Connection,
    branch: dict[str, Any],
    current_type: dict[str, Any],
) -> Callable[..., dict[str, Any]]:
    counter = {"n": 0}

    def _factory(
        customer_id: int,
        *,
        balance: Decimal | str | int = Decimal("0.00"),
        account_type_id: int | None = None,
        account_number: str | None = None,
    ) -> dict[str, Any]:
        counter["n"] += 1
        number = account_number or f"ACC-{counter['n']:06d}"
        return create_account(
            db_conn,
            number,
            customer_id,
            branch["branch_id"],
            account_type_id if account_type_id is not None else current_type["account_type_id"],
            initial_balance=balance,
        )

    return _factory
