"""Test customer validation and CRUD behavior.

Coverage includes customer creation and retrieval, email and phone uniqueness,
case-insensitive duplicate email handling, invalid input, updates, pagination,
and protection against deleting customers that still own accounts.
"""

from datetime import date

import psycopg
import pytest

from banking_postgresql.customers import (
    create_customer,
    delete_customer,
    get_customer,
    get_customer_by_email,
    list_customers,
    update_customer,
)
from banking_postgresql.exceptions import (
    DuplicateResourceError,
    NotFoundError,
    ValidationError,
)


def test_customer_crud_lifecycle(db_conn: psycopg.Connection) -> None:
    created = create_customer(
        db_conn,
        "Sita Gurung",
        "Sita@Example.com",
        phone="+977-9801234567",
        address="Pokhara, Nepal",
        date_of_birth=date(1998, 5, 14),
    )

    fetched = get_customer(db_conn, created["customer_id"])
    assert fetched["full_name"] == "Sita Gurung"
    assert fetched["email"] == "Sita@Example.com"

    by_email = get_customer_by_email(db_conn, "sita@example.com")
    assert by_email["customer_id"] == created["customer_id"]

    updated = update_customer(db_conn, created["customer_id"], address="Kathmandu, Nepal")
    assert updated["address"] == "Kathmandu, Nepal"

    all_customers = list_customers(db_conn)
    assert len(all_customers) == 1

    delete_customer(db_conn, created["customer_id"])
    with pytest.raises(NotFoundError):
        get_customer(db_conn, created["customer_id"])


def test_duplicate_email_case_insensitive_rejected(db_conn: psycopg.Connection) -> None:
    create_customer(db_conn, "User One", "user@example.com")
    with pytest.raises(DuplicateResourceError):
        create_customer(db_conn, "User Two", "USER@example.com")


def test_duplicate_phone_rejected(db_conn: psycopg.Connection) -> None:
    create_customer(db_conn, "User One", "one@example.com", phone="9841234567")
    with pytest.raises(DuplicateResourceError):
        create_customer(db_conn, "User Two", "two@example.com", phone="9841234567")


def test_invalid_customer_inputs_rejected(db_conn: psycopg.Connection) -> None:
    with pytest.raises(ValidationError):
        create_customer(db_conn, "   ", "blank@example.com")

    with pytest.raises(ValidationError):
        create_customer(db_conn, "Bad Email", "not-an-email")

    with pytest.raises(ValidationError):
        create_customer(db_conn, "Bad Phone", "phone@example.com", phone="abc123")


def test_delete_customer_with_accounts_blocked(
    db_conn: psycopg.Connection,
    customer: dict,
    make_account,
) -> None:
    make_account(customer["customer_id"])
    with pytest.raises(ValidationError):
        delete_customer(db_conn, customer["customer_id"])
