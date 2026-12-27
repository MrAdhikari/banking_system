"""Test financial transaction behavior and ledger outcomes.

Coverage includes successful deposits, withdrawals and transfers; minimum
balance and insufficient-funds errors; invalid destination and frozen-account
cases; reversals; account history; and balance-ledger reconciliation.
"""

from decimal import Decimal

import psycopg
import pytest

from banking_postgresql.accounts import get_account_balance, update_account_status
from banking_postgresql.customers import create_customer
from banking_postgresql.exceptions import (
    AccountStatusError,
    InsufficientFundsError,
    ValidationError,
)
from banking_postgresql.reports import (
    get_branch_summary,
    get_daily_transaction_summary,
    get_ledger_reconciliation,
    get_top_customers,
)
from banking_postgresql.transactions import (
    deposit,
    get_account_history,
    get_transaction,
    reverse_transaction,
    transfer,
    withdraw,
)


def test_deposit_withdraw_transfer_and_reconciliation(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    other = create_customer(db_conn, "Bina Rai", "bina@example.com")
    acc_a = make_account(customer["customer_id"], balance=Decimal("10000.00"))
    acc_b = make_account(other["customer_id"], balance=Decimal("2000.00"))

    dep = deposit(db_conn, acc_a["account_id"], Decimal("1500.00"), description="Cash deposit")
    assert dep["balance_after"] == Decimal("11500.00")

    wd = withdraw(db_conn, acc_a["account_id"], Decimal("500.00"), description="ATM withdrawal")
    assert wd["balance_after"] == Decimal("11000.00")

    tx = transfer(
        db_conn,
        acc_a["account_id"],
        acc_b["account_id"],
        Decimal("5000.00"),
        description="Rent payment",
    )
    assert tx["source_balance_after"] == Decimal("6000.00")
    assert tx["destination_balance_after"] == Decimal("7000.00")

    history = get_account_history(db_conn, acc_a["account_id"])
    assert history[0]["running_balance"] == Decimal("6000.00")
    assert len(history) == 4

    assert get_ledger_reconciliation(db_conn, only_discrepancies=True) == []
    assert len(get_branch_summary(db_conn)) == 1
    assert len(get_daily_transaction_summary(db_conn)) >= 1
    assert get_top_customers(db_conn, limit=1)[0]["total_balance"] == Decimal("7000.00")


def test_minimum_balance_and_insufficient_funds(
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

    with pytest.raises(InsufficientFundsError):
        withdraw(db_conn, acc["account_id"], Decimal("600.00"))

    with pytest.raises(InsufficientFundsError):
        withdraw(db_conn, acc["account_id"], Decimal("2000.00"))

    assert get_account_balance(db_conn, acc["account_id"]) == Decimal("1000.00")


def test_invalid_transfer_and_frozen_account_blocked(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc_a = make_account(customer["customer_id"], balance=Decimal("1000.00"))
    acc_b = make_account(customer["customer_id"], balance=Decimal("0.00"))

    with pytest.raises(ValidationError):
        transfer(db_conn, acc_a["account_id"], acc_a["account_id"], Decimal("100.00"))

    update_account_status(db_conn, acc_b["account_id"], "frozen")
    with pytest.raises(AccountStatusError):
        transfer(db_conn, acc_a["account_id"], acc_b["account_id"], Decimal("100.00"))

    assert get_account_balance(db_conn, acc_a["account_id"]) == Decimal("1000.00")


def test_reverse_transfer_keeps_ledger_reconciled(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    acc_a = make_account(customer["customer_id"], balance=Decimal("5000.00"))
    acc_b = make_account(customer["customer_id"], balance=Decimal("1000.00"))

    tx = transfer(db_conn, acc_a["account_id"], acc_b["account_id"], Decimal("2000.00"))
    rev = reverse_transaction(db_conn, tx["transaction_id"])
    assert rev["reversed_transaction_id"] == tx["transaction_id"]

    orig = get_transaction(db_conn, tx["transaction_id"])
    assert orig["status"] == "reversed"
    assert len(orig["entries"]) == 2

    assert get_account_balance(db_conn, acc_a["account_id"]) == Decimal("5000.00")
    assert get_account_balance(db_conn, acc_b["account_id"]) == Decimal("1000.00")
    assert get_ledger_reconciliation(db_conn, only_discrepancies=True) == []
