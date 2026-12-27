"""Execute ACID, concurrency-safe, and idempotent financial operations.

This module normalizes monetary values, locks accounts in a stable order,
inserts and reconciles debit/credit ledger entries, and provides deposits,
withdrawals, transfers, reversals, transaction lookups, and account history.
Repeated references are matched or rejected by idempotency rules before work
is performed, while PostgreSQL transactions coordinate commit and rollback.
"""

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg import errors

from banking_postgresql.database.queries import fetch_all, fetch_one
from banking_postgresql.exceptions import (
    AccountStatusError,
    IdempotencyConflictError,
    InsufficientFundsError,
    NotFoundError,
    ValidationError,
)


def _normalize_amount(amount: Decimal | str | float) -> Decimal:
    """Parse and validate a strictly positive 2-decimal monetary amount."""
    try:
        dec = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"Invalid transaction amount: {amount!r}") from exc

    if not dec.is_finite():
        raise ValidationError(f"Transaction amount must be finite: {amount!r}")

    quantized = dec.quantize(Decimal("0.01"))
    if quantized != dec:
        raise ValidationError(
            f"Transaction amount cannot have more than 2 decimal places: {amount!r}"
        )
    if quantized <= Decimal("0.00"):
        raise ValidationError("Transaction amount must be greater than zero.")
    return quantized


def _validate_idempotent_match(
    existing: dict[str, Any],
    *,
    expected_type: str,
    expected_amount: Decimal,
) -> dict[str, Any]:
    """Return existing transaction marked duplicate if parameters match, else raise."""
    if (
        existing["transaction_type"] != expected_type
        or existing["amount"] != expected_amount
    ):
        raise IdempotencyConflictError(
            f"reference_id {existing['reference_id']} was already used for a "
            f"{existing['transaction_type']} of {existing['amount']}, "
            f"not a {expected_type} of {expected_amount}."
        )
    result = dict(existing)
    result["is_duplicate"] = True
    return result


def _find_by_reference(
    conn: psycopg.Connection,
    reference_id: UUID,
) -> dict[str, Any] | None:
    return fetch_one(
        conn,
        """
        SELECT transaction_id, reference_id, transaction_type, amount,
               status, description, created_at
        FROM transactions
        WHERE reference_id = %s
        """,
        (reference_id,),
    )


def _insert_transaction_idempotent(
    conn: psycopg.Connection,
    *,
    reference_id: UUID,
    transaction_type: str,
    amount: Decimal,
    description: str | None,
) -> tuple[dict[str, Any], bool]:
    """Insert a completed transaction using a savepoint for concurrent idempotency.

    Returns ``(row, is_duplicate)``.
    """
    cleaned_desc = description.strip() if description is not None else None
    if cleaned_desc == "":
        cleaned_desc = None

    try:
        with conn.transaction():
            row = fetch_one(
                conn,
                """
                INSERT INTO transactions (
                    reference_id, transaction_type, amount, status, description
                )
                VALUES (%s, %s, %s, 'completed', %s)
                RETURNING transaction_id, reference_id, transaction_type, amount,
                          status, description, created_at
                """,
                (reference_id, transaction_type, amount, cleaned_desc),
            )
            assert row is not None
            return row, False
    except errors.UniqueViolation:
        existing = _find_by_reference(conn, reference_id)
        if existing is None:
            raise
        matched = _validate_idempotent_match(
            existing,
            expected_type=transaction_type,
            expected_amount=amount,
        )
        return matched, True


def _lock_account(conn: psycopg.Connection, account_id: int) -> dict[str, Any]:
    """Acquire a FOR UPDATE row lock on a single account joined with minimum_balance."""
    row = fetch_one(
        conn,
        """
        SELECT a.account_id, a.account_number, a.balance, a.status, at.minimum_balance
        FROM accounts a
        INNER JOIN account_types at
            ON at.account_type_id = a.account_type_id
        WHERE a.account_id = %s
        FOR UPDATE OF a
        """,
        (account_id,),
    )
    if row is None:
        raise NotFoundError(f"Account {account_id} not found.")
    return row


def _lock_accounts_ordered(
    conn: psycopg.Connection,
    first_id: int,
    second_id: int,
) -> dict[int, dict[str, Any]]:
    """Lock two accounts in ascending account_id order to prevent deadlocks."""
    rows = fetch_all(
        conn,
        """
        SELECT a.account_id, a.account_number, a.balance, a.status, at.minimum_balance
        FROM accounts a
        INNER JOIN account_types at
            ON at.account_type_id = a.account_type_id
        WHERE a.account_id IN (%s, %s)
        ORDER BY a.account_id
        FOR UPDATE OF a
        """,
        (first_id, second_id),
    )
    locked = {row["account_id"]: row for row in rows}
    for acc_id in (first_id, second_id):
        if acc_id not in locked:
            raise NotFoundError(f"Account {acc_id} not found.")
    return locked


def _require_active(account: dict[str, Any]) -> None:
    if account["status"] != "active":
        raise AccountStatusError(
            f"Account {account['account_id']} is {account['status']} and cannot process transactions."
        )


def deposit(
    conn: psycopg.Connection,
    account_id: int,
    amount: Decimal | str | float,
    *,
    reference_id: UUID | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Deposit funds into an active account atomically and idempotently."""
    tx_amount = _normalize_amount(amount)
    ref = reference_id or uuid4()

    existing = _find_by_reference(conn, ref)
    if existing is not None:
        return _validate_idempotent_match(
            existing,
            expected_type="deposit",
            expected_amount=tx_amount,
        )

    with conn.transaction():
        tx_row, is_dup = _insert_transaction_idempotent(
            conn,
            reference_id=ref,
            transaction_type="deposit",
            amount=tx_amount,
            description=description,
        )
        if is_dup:
            return tx_row

        account = _lock_account(conn, account_id)
        _require_active(account)

        updated = fetch_one(
            conn,
            """
            UPDATE accounts
            SET balance = balance + %s
            WHERE account_id = %s
            RETURNING balance
            """,
            (tx_amount, account_id),
        )
        assert updated is not None

        fetch_one(
            conn,
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'credit', %s)
            RETURNING entry_id
            """,
            (tx_row["transaction_id"], account_id, tx_amount),
        )

    result = dict(tx_row)
    result["balance_after"] = updated["balance"]
    result["is_duplicate"] = False
    return result


def withdraw(
    conn: psycopg.Connection,
    account_id: int,
    amount: Decimal | str | float,
    *,
    reference_id: UUID | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Withdraw funds from an active account with row locking and minimum-balance check."""
    tx_amount = _normalize_amount(amount)
    ref = reference_id or uuid4()

    existing = _find_by_reference(conn, ref)
    if existing is not None:
        return _validate_idempotent_match(
            existing,
            expected_type="withdrawal",
            expected_amount=tx_amount,
        )

    with conn.transaction():
        tx_row, is_dup = _insert_transaction_idempotent(
            conn,
            reference_id=ref,
            transaction_type="withdrawal",
            amount=tx_amount,
            description=description,
        )
        if is_dup:
            return tx_row

        account = _lock_account(conn, account_id)
        _require_active(account)

        new_balance = account["balance"] - tx_amount
        if new_balance < Decimal("0.00"):
            raise InsufficientFundsError(
                f"Insufficient balance in account {account_id}: "
                f"available={account['balance']}, requested={tx_amount}."
            )
        if new_balance < account["minimum_balance"]:
            raise InsufficientFundsError(
                f"Withdrawal would drop account {account_id} below minimum balance "
                f"({account['minimum_balance']}): available={account['balance']}, requested={tx_amount}."
            )

        updated = fetch_one(
            conn,
            """
            UPDATE accounts
            SET balance = balance - %s
            WHERE account_id = %s
            RETURNING balance
            """,
            (tx_amount, account_id),
        )
        assert updated is not None

        fetch_one(
            conn,
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'debit', %s)
            RETURNING entry_id
            """,
            (tx_row["transaction_id"], account_id, tx_amount),
        )

    result = dict(tx_row)
    result["balance_after"] = updated["balance"]
    result["is_duplicate"] = False
    return result


def transfer(
    conn: psycopg.Connection,
    from_account_id: int,
    to_account_id: int,
    amount: Decimal | str | float,
    *,
    reference_id: UUID | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Transfer funds between two active accounts with deadlock-safe locking."""
    if from_account_id == to_account_id:
        raise ValidationError("Source and destination accounts must be different.")

    tx_amount = _normalize_amount(amount)
    ref = reference_id or uuid4()

    existing = _find_by_reference(conn, ref)
    if existing is not None:
        return _validate_idempotent_match(
            existing,
            expected_type="transfer",
            expected_amount=tx_amount,
        )

    with conn.transaction():
        tx_row, is_dup = _insert_transaction_idempotent(
            conn,
            reference_id=ref,
            transaction_type="transfer",
            amount=tx_amount,
            description=description,
        )
        if is_dup:
            return tx_row

        locked = _lock_accounts_ordered(conn, from_account_id, to_account_id)
        source = locked[from_account_id]
        dest = locked[to_account_id]

        _require_active(source)
        _require_active(dest)

        source_new_balance = source["balance"] - tx_amount
        if source_new_balance < Decimal("0.00"):
            raise InsufficientFundsError(
                f"Insufficient balance in source account {from_account_id}: "
                f"available={source['balance']}, requested={tx_amount}."
            )
        if source_new_balance < source["minimum_balance"]:
            raise InsufficientFundsError(
                f"Transfer would drop account {from_account_id} below minimum balance "
                f"({source['minimum_balance']}): available={source['balance']}, requested={tx_amount}."
            )

        updated_source = fetch_one(
            conn,
            """
            UPDATE accounts
            SET balance = balance - %s
            WHERE account_id = %s
            RETURNING balance
            """,
            (tx_amount, from_account_id),
        )
        updated_dest = fetch_one(
            conn,
            """
            UPDATE accounts
            SET balance = balance + %s
            WHERE account_id = %s
            RETURNING balance
            """,
            (tx_amount, to_account_id),
        )
        assert updated_source is not None and updated_dest is not None

        fetch_one(
            conn,
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'debit', %s)
            RETURNING entry_id
            """,
            (tx_row["transaction_id"], from_account_id, tx_amount),
        )
        fetch_one(
            conn,
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'credit', %s)
            RETURNING entry_id
            """,
            (tx_row["transaction_id"], to_account_id, tx_amount),
        )

    result = dict(tx_row)
    result["source_balance_after"] = updated_source["balance"]
    result["destination_balance_after"] = updated_dest["balance"]
    result["is_duplicate"] = False
    return result


def reverse_transaction(
    conn: psycopg.Connection,
    transaction_id: int,
    *,
    reference_id: UUID | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Reverse a completed transaction by recording offsetting ledger entries.

    Original ledger entries remain immutable; the original transaction status
    transitions to ``'reversed'``.
    """
    ref = reference_id or uuid4()
    desc = description or f"Reversal of transaction {transaction_id}"

    with conn.transaction():
        original = fetch_one(
            conn,
            """
            SELECT transaction_id, reference_id, transaction_type, amount, status
            FROM transactions
            WHERE transaction_id = %s
            FOR UPDATE
            """,
            (transaction_id,),
        )
        if original is None:
            raise NotFoundError(f"Transaction {transaction_id} not found.")

        orig_type = original["transaction_type"]
        if orig_type == "deposit":
            rev_type = "withdrawal"
        elif orig_type == "withdrawal":
            rev_type = "deposit"
        else:
            rev_type = "transfer"

        existing = _find_by_reference(conn, ref)
        if existing is not None:
            return _validate_idempotent_match(
                existing,
                expected_type=rev_type,
                expected_amount=original["amount"],
            )

        if original["status"] != "completed":
            raise ValidationError(
                f"Only completed transactions can be reversed (current status: {original['status']})."
            )

        entries = fetch_all(
            conn,
            """
            SELECT account_id, entry_type, amount
            FROM account_entries
            WHERE transaction_id = %s
            ORDER BY account_id
            """,
            (transaction_id,),
        )
        if not entries:
            raise ValidationError(f"Transaction {transaction_id} has no ledger entries.")

        tx_row, is_dup = _insert_transaction_idempotent(
            conn,
            reference_id=ref,
            transaction_type=rev_type,
            amount=original["amount"],
            description=desc,
        )
        if is_dup:
            return tx_row

        account_ids = sorted({entry["account_id"] for entry in entries})
        locked_rows = fetch_all(
            conn,
            """
            SELECT a.account_id, a.balance, a.status, at.minimum_balance
            FROM accounts a
            INNER JOIN account_types at
                ON at.account_type_id = a.account_type_id
            WHERE a.account_id = ANY(%s)
            ORDER BY a.account_id
            FOR UPDATE OF a
            """,
            (account_ids,),
        )
        locked = {row["account_id"]: row for row in locked_rows}

        for entry in entries:
            acc = locked[entry["account_id"]]
            _require_active(acc)
            reverse_entry_type = "debit" if entry["entry_type"] == "credit" else "credit"
            delta = -entry["amount"] if reverse_entry_type == "debit" else entry["amount"]
            new_balance = acc["balance"] + delta

            if new_balance < Decimal("0.00") or (
                delta < Decimal("0.00") and new_balance < acc["minimum_balance"]
            ):
                raise InsufficientFundsError(
                    f"Reversal would violate balance constraints for account {acc['account_id']}."
                )

            acc["balance"] = new_balance
            fetch_one(
                conn,
                """
                UPDATE accounts
                SET balance = balance + %s
                WHERE account_id = %s
                RETURNING balance
                """,
                (delta, acc["account_id"]),
            )
            fetch_one(
                conn,
                """
                INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
                VALUES (%s, %s, %s, %s)
                RETURNING entry_id
                """,
                (tx_row["transaction_id"], acc["account_id"], reverse_entry_type, entry["amount"]),
            )

        fetch_one(
            conn,
            """
            UPDATE transactions
            SET status = 'reversed'
            WHERE transaction_id = %s
            RETURNING transaction_id
            """,
            (transaction_id,),
        )

    result = dict(tx_row)
    result["reversed_transaction_id"] = transaction_id
    result["is_duplicate"] = False
    return result


def get_transaction(conn: psycopg.Connection, transaction_id: int) -> dict[str, Any]:
    """Retrieve a transaction and its ledger entries by transaction_id."""
    tx = fetch_one(
        conn,
        """
        SELECT transaction_id, reference_id, transaction_type, amount,
               status, description, created_at
        FROM transactions
        WHERE transaction_id = %s
        """,
        (transaction_id,),
    )
    if tx is None:
        raise NotFoundError(f"Transaction {transaction_id} not found.")

    entries = fetch_all(
        conn,
        """
        SELECT entry_id, account_id, entry_type, amount, created_at
        FROM account_entries
        WHERE transaction_id = %s
        ORDER BY entry_id
        """,
        (transaction_id,),
    )
    tx["entries"] = entries
    return tx


def get_transaction_by_reference(
    conn: psycopg.Connection,
    reference_id: UUID,
) -> dict[str, Any]:
    """Retrieve a transaction and its ledger entries by idempotency reference_id."""
    tx = _find_by_reference(conn, reference_id)
    if tx is None:
        raise NotFoundError(f"Transaction with reference_id {reference_id} not found.")
    return get_transaction(conn, tx["transaction_id"])


def get_account_history(
    conn: psycopg.Connection,
    account_id: int,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Return chronological ledger history (newest first) with running balance."""
    if limit < 1 or offset < 0:
        raise ValidationError("limit must be >= 1 and offset must be >= 0.")
    return fetch_all(
        conn,
        """
        SELECT *
        FROM v_account_ledger
        WHERE account_id = %s
        ORDER BY created_at DESC, entry_id DESC
        LIMIT %s OFFSET %s
        """,
        (account_id, limit, offset),
    )
