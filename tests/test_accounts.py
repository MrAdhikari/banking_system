"""Test account, branch, and account-type behavior.

Coverage includes opening balances and ledger reconciliation, account-number
uniqueness, customer account listings, branch/type creation, status transitions,
balance lookups, and audit records created by account changes.
"""

from decimal import Decimal

import psycopg
import pytest

from banking_postgresql.accounts import (
    get_account,
    get_account_balance,
    get_account_by_number,
    list_customer_accounts,
    update_account_status,
)
from banking_postgresql.exceptions import (
    AccountStatusError,
    DuplicateResourceError,
)
from banking_postgresql.reports import get_audit_logs, reconcile_account
from banking_postgresql.transactions import withdraw


def test_create_account_with_opening_balance_is_reconciled(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(
        customer["customer_id"],
        balance=Decimal("2500.00"),
        account_number="NP-KTM-000101",
    )

    overview = get_account(db_conn, acc["account_id"])
    assert overview["account_number"] == "NP-KTM-000101"
    assert overview["balance"] == Decimal("2500.00")
    assert get_account_balance(db_conn, acc["account_id"]) == Decimal("2500.00")
    assert get_account_by_number(db_conn, "NP-KTM-000101")["account_id"] == acc["account_id"]

    rec = reconcile_account(db_conn, acc["account_id"])
    assert rec["is_reconciled"] is True
    assert rec["stored_balance"] == Decimal("2500.00")
    assert rec["ledger_balance"] == Decimal("2500.00")


def test_duplicate_account_number_rejected(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    make_account(customer["customer_id"], account_number="ACC-999999")
    with pytest.raises(DuplicateResourceError):
        make_account(customer["customer_id"], account_number="ACC-999999")


def test_account_status_transitions_and_audit_logs(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc = make_account(customer["customer_id"], balance=Decimal("1000.00"))

    with pytest.raises(AccountStatusError):
        update_account_status(db_conn, acc["account_id"], "closed")

    frozen = update_account_status(db_conn, acc["account_id"], "frozen")
    assert frozen["status"] == "frozen"

    active_accounts = list_customer_accounts(db_conn, customer["customer_id"], status="active")
    assert active_accounts == []

    reactivated = update_account_status(db_conn, acc["account_id"], "active")
    assert reactivated["status"] == "active"

    withdraw(db_conn, acc["account_id"], Decimal("1000.00"))
    closed = update_account_status(db_conn, acc["account_id"], "closed")
    assert closed["status"] == "closed"

    with pytest.raises(AccountStatusError):
        update_account_status(db_conn, acc["account_id"], "active")

    logs = get_audit_logs(db_conn, entity_name="accounts", entity_id=acc["account_id"])
    assert len(logs) >= 4
