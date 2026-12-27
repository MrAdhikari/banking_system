"""Test retry and concurrency behavior for idempotent transactions.

The module verifies that reused reference IDs return the original matching
operation, mismatched parameters are rejected, and simultaneous duplicate
requests execute only once without creating duplicate money movements.
"""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest

from banking_postgresql.accounts import get_account_balance
from banking_postgresql.database import get_connection
from banking_postgresql.exceptions import IdempotencyConflictError
from banking_postgresql.reports import get_ledger_reconciliation
from banking_postgresql.transactions import (
    deposit,
    reverse_transaction,
    transfer,
    withdraw,
)


def test_sequential_idempotent_deposit_transfer_and_reversal(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc_a = make_account(customer["customer_id"], balance=Decimal("5000.00"))
    acc_b = make_account(customer["customer_id"], balance=Decimal("0.00"))

    dep_ref = uuid4()
    first_dep = deposit(db_conn, acc_a["account_id"], Decimal("1000.00"), reference_id=dep_ref)
    retry_dep = deposit(db_conn, acc_a["account_id"], Decimal("1000.00"), reference_id=dep_ref)
    assert first_dep["is_duplicate"] is False
    assert retry_dep["is_duplicate"] is True
    assert first_dep["transaction_id"] == retry_dep["transaction_id"]
    assert get_account_balance(db_conn, acc_a["account_id"]) == Decimal("6000.00")

    tx_ref = uuid4()
    first_tx = transfer(
        db_conn, acc_a["account_id"], acc_b["account_id"], Decimal("2500.00"), reference_id=tx_ref
    )
    retry_tx = transfer(
        db_conn, acc_a["account_id"], acc_b["account_id"], Decimal("2500.00"), reference_id=tx_ref
    )
    assert retry_tx["is_duplicate"] is True
    assert first_tx["transaction_id"] == retry_tx["transaction_id"]
    assert get_account_balance(db_conn, acc_a["account_id"]) == Decimal("3500.00")
    assert get_account_balance(db_conn, acc_b["account_id"]) == Decimal("2500.00")

    rev_ref = uuid4()
    first_rev = reverse_transaction(db_conn, first_tx["transaction_id"], reference_id=rev_ref)
    retry_rev = reverse_transaction(db_conn, first_tx["transaction_id"], reference_id=rev_ref)
    assert retry_rev["is_duplicate"] is True
    assert first_rev["transaction_id"] == retry_rev["transaction_id"]
    assert get_account_balance(db_conn, acc_a["account_id"]) == Decimal("6000.00")
    assert get_account_balance(db_conn, acc_b["account_id"]) == Decimal("0.00")
    assert get_ledger_reconciliation(db_conn, only_discrepancies=True) == []


def test_idempotency_conflict_raises(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(customer["customer_id"], balance=Decimal("5000.00"))
    ref = uuid4()
    deposit(db_conn, acc["account_id"], Decimal("500.00"), reference_id=ref)

    with pytest.raises(IdempotencyConflictError):
        deposit(db_conn, acc["account_id"], Decimal("600.00"), reference_id=ref)

    with pytest.raises(IdempotencyConflictError):
        withdraw(db_conn, acc["account_id"], Decimal("500.00"), reference_id=ref)


def test_concurrent_duplicate_withdrawal_executes_once(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(customer["customer_id"], balance=Decimal("10000.00"))
    account_id = acc["account_id"]
    shared_ref = uuid4()
    barrier = Barrier(2)

    def _run_withdraw(_: int) -> int:
        with get_connection() as conn:
            barrier.wait()
            tx = withdraw(conn, account_id, Decimal("8000.00"), reference_id=shared_ref)
            return tx["transaction_id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        tx_ids = list(pool.map(_run_withdraw, [1, 2]))

    assert tx_ids[0] == tx_ids[1]
    assert get_account_balance(db_conn, account_id) == Decimal("2000.00")
    assert get_ledger_reconciliation(db_conn, only_discrepancies=True) == []
