"""Test database-level constraints, triggers, and append-only integrity.

Coverage includes foreign keys, negative amounts, account status rules,
deferred ledger balancing, frozen-account postings, minimum balances, immutable
ledger entries, audit JSON structure, and raw SQL behavior bypassing services.
"""

from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors

from banking_postgresql.accounts import update_account_status
from banking_postgresql.transactions import deposit


def test_invalid_foreign_key_rejected(
    db_conn: psycopg.Connection,
    branch: dict,
    current_type: dict,
) -> None:
    with pytest.raises(errors.ForeignKeyViolation), db_conn.transaction():
        db_conn.execute(
            """
            INSERT INTO accounts (account_number, customer_id, branch_id, account_type_id)
            VALUES ('ACC-000099', 999999, %s, %s)
            """,
            (branch["branch_id"], current_type["account_type_id"]),
        )


def test_negative_transaction_amount_rejected(db_conn: psycopg.Connection) -> None:
    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        db_conn.execute(
            """
            INSERT INTO transactions (reference_id, transaction_type, amount, status)
            VALUES (%s, 'deposit', -100.00, 'pending')
            """,
            (uuid4(),),
        )


def test_invalid_account_status_and_closed_nonzero_balance_rejected(
    db_conn: psycopg.Connection,
    customer: dict,
    branch: dict,
    current_type: dict,
) -> None:
    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        db_conn.execute(
            """
            INSERT INTO accounts (account_number, customer_id, branch_id, account_type_id, status)
            VALUES ('ACC-BADSTAT', %s, %s, %s, 'suspended')
            """,
            (customer["customer_id"], branch["branch_id"], current_type["account_type_id"]),
        )

    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        db_conn.execute(
            """
            INSERT INTO accounts (
                account_number, customer_id, branch_id, account_type_id, balance, status
            )
            VALUES ('ACC-CLOSEDBAL', %s, %s, %s, 50.00, 'closed')
            """,
            (customer["customer_id"], branch["branch_id"], current_type["account_type_id"]),
        )


def test_unbalanced_transfer_rejected_by_deferred_trigger(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc_a = make_account(customer["customer_id"], balance=Decimal("500.00"))
    acc_b = make_account(customer["customer_id"], balance=Decimal("500.00"))

    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        cur = db_conn.execute(
            """
            INSERT INTO transactions (reference_id, transaction_type, amount, status)
            VALUES (%s, 'transfer', 200.00, 'completed')
            RETURNING transaction_id
            """,
            (uuid4(),),
        )
        tx_id = cur.fetchone()[0]
        db_conn.execute(
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'debit', 200.00)
            """,
            (tx_id, acc_a["account_id"]),
        )
        db_conn.execute(
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'credit', 150.00)
            """,
            (tx_id, acc_b["account_id"]),
        )
        db_conn.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_ledger_entries_are_immutable(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(customer["customer_id"])
    dep = deposit(db_conn, acc["account_id"], Decimal("100.00"))

    with pytest.raises(errors.IntegrityConstraintViolation), db_conn.transaction():
        db_conn.execute(
            "UPDATE account_entries SET amount = 999.00 WHERE transaction_id = %s",
            (dep["transaction_id"],),
        )

    with pytest.raises(errors.IntegrityConstraintViolation), db_conn.transaction():
        db_conn.execute(
            "DELETE FROM account_entries WHERE transaction_id = %s",
            (dep["transaction_id"],),
        )


def test_posting_to_frozen_account_rejected_by_trigger(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(customer["customer_id"])
    update_account_status(db_conn, acc["account_id"], "frozen")

    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        cur = db_conn.execute(
            """
            INSERT INTO transactions (reference_id, transaction_type, amount, status)
            VALUES (%s, 'deposit', 100.00, 'completed')
            RETURNING transaction_id
            """,
            (uuid4(),),
        )
        tx_id = cur.fetchone()[0]
        db_conn.execute(
            """
            INSERT INTO account_entries (transaction_id, account_id, entry_type, amount)
            VALUES (%s, %s, 'credit', 100.00)
            """,
            (tx_id, acc["account_id"]),
        )


def test_raw_sql_minimum_balance_trigger_enforced(
    db_conn: psycopg.Connection,
    customer: dict,
    savings_type: dict,
    make_account,
) -> None:
    acc = make_account(
        customer["customer_id"],
        balance=Decimal("1000.00"),
        account_type_id=savings_type["account_type_id"],
    )
    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        db_conn.execute(
            "UPDATE accounts SET balance = 200.00 WHERE account_id = %s",
            (acc["account_id"],),
        )


def test_audit_logs_details_must_be_json_object(db_conn: psycopg.Connection) -> None:
    with pytest.raises(errors.CheckViolation), db_conn.transaction():
        db_conn.execute(
            """
                INSERT INTO audit_logs (entity_name, action, details)
                VALUES ('system', 'test', '["not-an-object"]'::jsonb)
                """
        )
