"""Manage branches, account types, and customer accounts.

This service converts monetary inputs to two-decimal Decimal values, validates
account status transitions and opening balances, creates branch and account-type
reference records, and performs account lookups and listings.  Database uniqueness
and foreign-key failures are translated into domain exceptions for callers.
"""

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

import psycopg
from psycopg import errors

from banking_postgresql.database.queries import fetch_all, fetch_one
from banking_postgresql.exceptions import (
    AccountStatusError,
    DuplicateResourceError,
    NotFoundError,
    ValidationError,
)

VALID_ACCOUNT_STATUSES = frozenset({"active", "frozen", "closed"})


def _to_money(value: Decimal | str | float, *, allow_zero: bool = True) -> Decimal:
    """Convert numeric input to a 2-decimal-place Decimal amount."""
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"Invalid monetary amount: {value!r}") from exc

    if not dec.is_finite():
        raise ValidationError(f"Monetary amount must be finite: {value!r}")

    quantized = dec.quantize(Decimal("0.01"))
    if quantized != dec:
        raise ValidationError(f"Monetary amount cannot have more than 2 decimal places: {value!r}")

    if allow_zero and quantized < Decimal("0.00"):
        raise ValidationError("Monetary amount cannot be negative.")
    if not allow_zero and quantized <= Decimal("0.00"):
        raise ValidationError("Monetary amount must be greater than zero.")

    return quantized


def create_branch(
    conn: psycopg.Connection,
    branch_name: str,
    branch_code: str,
    address: str,
) -> dict[str, Any]:
    """Create a bank branch and return the inserted row."""
    try:
        with conn.transaction():
            row = fetch_one(
                conn,
                """
                INSERT INTO branches (branch_name, branch_code, address)
                VALUES (%s, %s, %s)
                RETURNING branch_id, branch_name, branch_code, address, created_at
                """,
                (branch_name.strip(), branch_code.strip(), address.strip()),
            )
    except errors.UniqueViolation as exc:
        raise DuplicateResourceError(
            f"Branch code {branch_code!r} already exists."
        ) from exc
    except errors.CheckViolation as exc:
        raise ValidationError(f"Invalid branch data: {exc.diag.constraint_name}") from exc

    assert row is not None
    return row


def get_branch(conn: psycopg.Connection, branch_id: int) -> dict[str, Any]:
    """Retrieve a branch by ID."""
    row = fetch_one(
        conn,
        """
        SELECT branch_id, branch_name, branch_code, address, created_at
        FROM branches
        WHERE branch_id = %s
        """,
        (branch_id,),
    )
    if row is None:
        raise NotFoundError(f"Branch {branch_id} not found.")
    return row


def list_branches(conn: psycopg.Connection) -> list[dict[str, Any]]:
    """Return all bank branches ordered by branch_id."""
    return fetch_all(
        conn,
        """
        SELECT branch_id, branch_name, branch_code, address, created_at
        FROM branches
        ORDER BY branch_id
        """,
    )


def create_account_type(
    conn: psycopg.Connection,
    type_name: str,
    minimum_balance: Decimal | str | float = Decimal("0.00"),
) -> dict[str, Any]:
    """Create an account category (e.g., savings, current)."""
    min_bal = _to_money(minimum_balance, allow_zero=True)
    try:
        with conn.transaction():
            row = fetch_one(
                conn,
                """
                INSERT INTO account_types (type_name, minimum_balance)
                VALUES (%s, %s)
                RETURNING account_type_id, type_name, minimum_balance
                """,
                (type_name.strip(), min_bal),
            )
    except errors.UniqueViolation as exc:
        raise DuplicateResourceError(
            f"Account type {type_name!r} already exists."
        ) from exc
    except errors.CheckViolation as exc:
        raise ValidationError(
            f"Invalid account type data: {exc.diag.constraint_name}"
        ) from exc

    assert row is not None
    return row


def get_account_type(conn: psycopg.Connection, account_type_id: int) -> dict[str, Any]:
    """Retrieve an account type by ID."""
    row = fetch_one(
        conn,
        """
        SELECT account_type_id, type_name, minimum_balance
        FROM account_types
        WHERE account_type_id = %s
        """,
        (account_type_id,),
    )
    if row is None:
        raise NotFoundError(f"Account type {account_type_id} not found.")
    return row


def list_account_types(conn: psycopg.Connection) -> list[dict[str, Any]]:
    """Return all account types ordered by account_type_id."""
    return fetch_all(
        conn,
        """
        SELECT account_type_id, type_name, minimum_balance
        FROM account_types
        ORDER BY account_type_id
        """,
    )


def create_account(
    conn: psycopg.Connection,
    account_number: str,
    customer_id: int,
    branch_id: int,
    account_type_id: int,
    *,
    initial_balance: Decimal | str | float = Decimal("0.00"),
) -> dict[str, Any]:
    """Create a customer account.

    If ``initial_balance`` is greater than zero, an opening deposit transaction
    and corresponding credit ledger entry are recorded atomically so that the
    account stays reconciled with ``account_entries``.
    """
    opening_amount = _to_money(initial_balance, allow_zero=True)

    try:
        with conn.transaction():
            account = fetch_one(
                conn,
                """
                INSERT INTO accounts (
                    account_number, customer_id, branch_id, account_type_id, balance, status
                )
                VALUES (%s, %s, %s, %s, %s, 'active')
                RETURNING account_id, account_number, customer_id, branch_id,
                          account_type_id, balance, status, created_at
                """,
                (
                    account_number.strip(),
                    customer_id,
                    branch_id,
                    account_type_id,
                    opening_amount,
                ),
            )
            assert account is not None

            if opening_amount > Decimal("0.00"):
                tx = fetch_one(
                    conn,
                    """
                    INSERT INTO transactions (reference_id, transaction_type, amount, status, description)
                    VALUES (%s, 'deposit', %s, 'completed', 'Opening balance deposit')
                    RETURNING transaction_id
                    """,
                    (uuid4(), opening_amount),
                )
                assert tx is not None
                fetch_one(
                    conn,
                    """
                    INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
                    VALUES (%s, %s, 'credit', %s)
                    RETURNING entry_id
                    """,
                    (tx["transaction_id"], account["account_id"], opening_amount),
                )
    except errors.UniqueViolation as exc:
        raise DuplicateResourceError(
            f"Account number {account_number!r} already exists."
        ) from exc
    except errors.ForeignKeyViolation as exc:
        raise ValidationError(
            f"Invalid reference while creating account: {exc.diag.constraint_name}"
        ) from exc
    except errors.CheckViolation as exc:
        raise ValidationError(
            f"Invalid account data: {exc.diag.constraint_name}"
        ) from exc

    return account


def get_account(conn: psycopg.Connection, account_id: int) -> dict[str, Any]:
    """Retrieve enriched account details from v_account_overview."""
    row = fetch_one(
        conn,
        "SELECT * FROM v_account_overview WHERE account_id = %s",
        (account_id,),
    )
    if row is None:
        raise NotFoundError(f"Account {account_id} not found.")
    return row


def get_account_by_number(conn: psycopg.Connection, account_number: str) -> dict[str, Any]:
    """Retrieve enriched account details by account number."""
    row = fetch_one(
        conn,
        "SELECT * FROM v_account_overview WHERE account_number = %s",
        (account_number.strip(),),
    )
    if row is None:
        raise NotFoundError(f"Account {account_number!r} not found.")
    return row


def list_customer_accounts(
    conn: psycopg.Connection,
    customer_id: int,
    *,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Return accounts belonging to a customer, optionally filtered by status."""
    if status is not None:
        if status not in VALID_ACCOUNT_STATUSES:
            raise ValidationError(f"Invalid account status: {status!r}")
        return fetch_all(
            conn,
            """
            SELECT *
            FROM v_account_overview
            WHERE customer_id = %s AND status = %s
            ORDER BY account_id
            """,
            (customer_id, status),
        )

    return fetch_all(
        conn,
        """
        SELECT *
        FROM v_account_overview
        WHERE customer_id = %s
        ORDER BY account_id
        """,
        (customer_id,),
    )


def update_account_status(
    conn: psycopg.Connection,
    account_id: int,
    new_status: str,
) -> dict[str, Any]:
    """Transition an account to a new status with row-level locking."""
    if new_status not in VALID_ACCOUNT_STATUSES:
        raise ValidationError(f"Invalid account status: {new_status!r}")

    with conn.transaction():
        current = fetch_one(
            conn,
            """
            SELECT account_id, balance, status
            FROM accounts
            WHERE account_id = %s
            FOR UPDATE
            """,
            (account_id,),
        )
        if current is None:
            raise NotFoundError(f"Account {account_id} not found.")

        if current["status"] == "closed" and new_status != "closed":
            raise AccountStatusError(
                f"Closed account {account_id} cannot be reopened."
            )

        if new_status == "closed" and current["balance"] != Decimal("0.00"):
            raise AccountStatusError(
                f"Account {account_id} cannot be closed with non-zero balance ({current['balance']})."
            )

        updated = fetch_one(
            conn,
            """
            UPDATE accounts
            SET status = %s
            WHERE account_id = %s
            RETURNING account_id, account_number, customer_id, branch_id,
                      account_type_id, balance, status, created_at
            """,
            (new_status, account_id),
        )

    assert updated is not None
    return updated


def get_account_balance(conn: psycopg.Connection, account_id: int) -> Decimal:
    """Return the current balance of an account."""
    row = fetch_one(
        conn,
        "SELECT get_account_balance(%s) AS balance",
        (account_id,),
    )
    if row is None or row["balance"] is None:
        raise NotFoundError(f"Account {account_id} not found.")
    return row["balance"]
