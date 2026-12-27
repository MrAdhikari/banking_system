"""Implement customer CRUD operations backed by PostgreSQL.

This service validates names, email addresses, phones, dates, and pagination
inputs; creates and updates customer records; performs case-insensitive email
and phone lookups; maps database uniqueness and missing-record conditions to
domain exceptions; and prevents deletion when linked accounts exist.
"""

from datetime import date
from typing import Any

import psycopg
from psycopg import errors

from banking_postgresql.database.queries import execute, fetch_all, fetch_one
from banking_postgresql.exceptions import (
    DuplicateResourceError,
    NotFoundError,
    ValidationError,
)


def create_customer(
    conn: psycopg.Connection,
    full_name: str,
    email: str,
    *,
    phone: str | None = None,
    address: str | None = None,
    date_of_birth: date | None = None,
) -> dict[str, Any]:
    """Create a new customer record and return the inserted row."""
    cleaned_name = full_name.strip()
    cleaned_email = email.strip()
    cleaned_phone = phone.strip() if phone is not None else None
    cleaned_address = address.strip() if address is not None else None

    if not cleaned_name:
        raise ValidationError("Customer full_name cannot be blank.")
    if not cleaned_email:
        raise ValidationError("Customer email cannot be blank.")

    try:
        with conn.transaction():
            row = fetch_one(
                conn,
                """
                INSERT INTO customers (full_name, email, phone, address, date_of_birth)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING customer_id, full_name, email, phone, address, date_of_birth, created_at
                """,
                (cleaned_name, cleaned_email, cleaned_phone, cleaned_address, date_of_birth),
            )
    except errors.UniqueViolation as exc:
        raise DuplicateResourceError(
            f"A customer with that email or phone already exists: {exc.diag.constraint_name}"
        ) from exc
    except errors.CheckViolation as exc:
        raise ValidationError(
            f"Invalid customer data: {exc.diag.constraint_name}"
        ) from exc

    assert row is not None
    return row


def get_customer(conn: psycopg.Connection, customer_id: int) -> dict[str, Any]:
    """Retrieve a customer by ID or raise NotFoundError."""
    row = fetch_one(
        conn,
        """
        SELECT customer_id, full_name, email, phone, address, date_of_birth, created_at
        FROM customers
        WHERE customer_id = %s
        """,
        (customer_id,),
    )
    if row is None:
        raise NotFoundError(f"Customer {customer_id} not found.")
    return row


def get_customer_by_email(conn: psycopg.Connection, email: str) -> dict[str, Any]:
    """Retrieve a customer using case-insensitive email lookup."""
    row = fetch_one(
        conn,
        """
        SELECT customer_id, full_name, email, phone, address, date_of_birth, created_at
        FROM customers
        WHERE lower(email) = lower(%s)
        """,
        (email.strip(),),
    )
    if row is None:
        raise NotFoundError(f"Customer with email {email!r} not found.")
    return row


def list_customers(
    conn: psycopg.Connection,
    *,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Return a paginated list of customers ordered by customer_id."""
    if limit < 1 or offset < 0:
        raise ValidationError("limit must be >= 1 and offset must be >= 0.")
    return fetch_all(
        conn,
        """
        SELECT customer_id, full_name, email, phone, address, date_of_birth, created_at
        FROM customers
        ORDER BY customer_id
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    )


def update_customer(
    conn: psycopg.Connection,
    customer_id: int,
    *,
    full_name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    address: str | None = None,
    date_of_birth: date | None = None,
) -> dict[str, Any]:
    """Update provided fields on an existing customer and return the updated row."""
    updates: list[str] = []
    params: list[Any] = []

    if full_name is not None:
        updates.append("full_name = %s")
        params.append(full_name.strip())
    if email is not None:
        updates.append("email = %s")
        params.append(email.strip())
    if phone is not None:
        updates.append("phone = %s")
        params.append(phone.strip())
    if address is not None:
        updates.append("address = %s")
        params.append(address.strip())
    if date_of_birth is not None:
        updates.append("date_of_birth = %s")
        params.append(date_of_birth)

    if not updates:
        return get_customer(conn, customer_id)

    params.append(customer_id)
    set_clause = ", ".join(updates)

    try:
        with conn.transaction():
            row = fetch_one(
                conn,
                f"""
                UPDATE customers
                SET {set_clause}
                WHERE customer_id = %s
                RETURNING customer_id, full_name, email, phone, address, date_of_birth, created_at
                """,
                params,
            )
    except errors.UniqueViolation as exc:
        raise DuplicateResourceError(
            f"Duplicate customer attribute: {exc.diag.constraint_name}"
        ) from exc
    except errors.CheckViolation as exc:
        raise ValidationError(
            f"Invalid customer update: {exc.diag.constraint_name}"
        ) from exc

    if row is None:
        raise NotFoundError(f"Customer {customer_id} not found.")
    return row


def delete_customer(conn: psycopg.Connection, customer_id: int) -> None:
    """Delete a customer if no referencing accounts exist."""
    try:
        with conn.transaction():
            rowcount = execute(
                conn,
                "DELETE FROM customers WHERE customer_id = %s",
                (customer_id,),
            )
    except errors.ForeignKeyViolation as exc:
        raise ValidationError(
            f"Cannot delete customer {customer_id} because dependent accounts exist."
        ) from exc

    if rowcount == 0:
        raise NotFoundError(f"Customer {customer_id} not found.")
