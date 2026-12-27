"""Test concurrency safety and deadlock prevention.

This module runs simultaneous operations on separate PostgreSQL connections.
It verifies that concurrent withdrawals cannot overdraw an account and that
opposite-direction transfers lock accounts in an order that avoids deadlocks
while preserving ledger reconciliation.
"""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import psycopg

from banking_postgresql.accounts import get_account_balance
from banking_postgresql.database import get_connection
from banking_postgresql.exceptions import InsufficientFundsError
from banking_postgresql.reports import get_ledger_reconciliation
from banking_postgresql.transactions import transfer, withdraw


def test_concurrent_withdrawals_cannot_overdraw(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(customer["customer_id"], balance=Decimal("10000.00"))
    account_id = acc["account_id"]
    barrier = Barrier(2)

    def _run_withdraw(amount: Decimal) -> str:
        with get_connection() as conn:
            barrier.wait()
            try:
                withdraw(conn, account_id, amount)
                return "ok"
            except InsufficientFundsError:
                return "insufficient"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_run_withdraw, [Decimal("8000.00"), Decimal("7000.00")]))

    assert sorted(results) == ["insufficient", "ok"]
    final_balance = get_account_balance(db_conn, account_id)
    assert final_balance in {Decimal("2000.00"), Decimal("3000.00")}
    assert get_ledger_reconciliation(db_conn, only_discrepancies=True) == []


def test_opposite_direction_concurrent_transfers_no_deadlock(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc_a = make_account(customer["customer_id"], balance=Decimal("10000.00"))
    acc_b = make_account(customer["customer_id"], balance=Decimal("10000.00"))
    barrier = Barrier(2)

    def _run_transfer(pair: tuple[int, int, Decimal]) -> None:
        src, dst, amount = pair
        with get_connection() as conn:
            barrier.wait()
            for _ in range(5):
                transfer(conn, src, dst, amount)

    tasks = [
        (acc_a["account_id"], acc_b["account_id"], Decimal("100.00")),
        (acc_b["account_id"], acc_a["account_id"], Decimal("150.00")),
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(_run_transfer, tasks))

    bal_a = get_account_balance(db_conn, acc_a["account_id"])
    bal_b = get_account_balance(db_conn, acc_b["account_id"])
    assert bal_a == Decimal("10250.00")
    assert bal_b == Decimal("9750.00")
    assert bal_a + bal_b == Decimal("20000.00")
    assert get_ledger_reconciliation(db_conn, only_discrepancies=True) == []
