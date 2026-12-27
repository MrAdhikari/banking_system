"""Provide reporting, reconciliation, audit, and query-plan helpers.

The functions aggregate branch and customer information, summarize transactions
by date, compare account balances with ledger totals, and display audit history.
reconcile_account() validates a single account and explain_query() wraps PostgreSQL
EXPLAIN output for use in performance analysis.
"""

from datetime import date
from typing import Any

import psycopg

from banking_postgresql.database.queries import Params, fetch_all, fetch_one
from banking_postgresql.exceptions import NotFoundError, ValidationError


def get_branch_summary(conn: psycopg.Connection) -> list[dict[str, Any]]:
    """Return per-branch account counts and total balances."""
    return fetch_all(
        conn,
        "SELECT * FROM v_branch_summary ORDER BY total_balance DESC, branch_id",
    )


def get_daily_transaction_summary(
    conn: psycopg.Connection,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Return daily transaction counts and volumes with optional date bounds."""
    clauses: list[str] = []
    params: list[Any] = []

    if start_date is not None:
        clauses.append("transaction_date >= %s")
        params.append(start_date)
    if end_date is not None:
        clauses.append("transaction_date <= %s")
        params.append(end_date)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return fetch_all(
        conn,
        f"""
        SELECT *
        FROM v_daily_transaction_summary
        {where_sql}
        ORDER BY transaction_date DESC, transaction_type, status
        """,
        params or None,
    )


def get_ledger_reconciliation(
    conn: psycopg.Connection,
    *,
    only_discrepancies: bool = False,
) -> list[dict[str, Any]]:
    """Compare stored account balances with completed ledger entries."""
    where_sql = "WHERE NOT is_reconciled" if only_discrepancies else ""
    return fetch_all(
        conn,
        f"""
        SELECT *
        FROM v_ledger_reconciliation
        {where_sql}
        ORDER BY ABS(discrepancy) DESC, account_id
        """,
    )


def reconcile_account(conn: psycopg.Connection, account_id: int) -> dict[str, Any]:
    """Reconcile a single account balance against completed ledger entries."""
    row = fetch_one(
        conn,
        "SELECT * FROM reconcile_account_balance(%s)",
        (account_id,),
    )
    if row is None:
        raise NotFoundError(f"Account {account_id} not found.")
    return row


def get_top_customers(
    conn: psycopg.Connection,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return top customers ranked by total combined balance."""
    if limit < 1:
        raise ValidationError("limit must be >= 1.")
    return fetch_all(
        conn,
        """
        SELECT
            c.customer_id,
            c.full_name,
            COUNT(a.account_id) AS account_count,
            COALESCE(SUM(a.balance), 0)::NUMERIC(18,2) AS total_balance,
            DENSE_RANK() OVER (ORDER BY COALESCE(SUM(a.balance), 0) DESC) AS balance_rank
        FROM customers c
        LEFT JOIN accounts a
            ON a.customer_id = c.customer_id
        GROUP BY c.customer_id, c.full_name
        ORDER BY total_balance DESC, c.customer_id
        LIMIT %s
        """,
        (limit,),
    )


def get_audit_logs(
    conn: psycopg.Connection,
    *,
    entity_name: str | None = None,
    entity_id: int | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Retrieve recent audit log records with optional entity filters."""
    if limit < 1:
        raise ValidationError("limit must be >= 1.")

    clauses: list[str] = []
    params: list[Any] = []

    if entity_name is not None:
        clauses.append("entity_name = %s")
        params.append(entity_name)
    if entity_id is not None:
        clauses.append("entity_id = %s")
        params.append(entity_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    return fetch_all(
        conn,
        f"""
        SELECT audit_log_id, entity_name, entity_id, action, actor, details, created_at
        FROM audit_logs
        {where_sql}
        ORDER BY created_at DESC, audit_log_id DESC
        LIMIT %s
        """,
        params,
    )


def explain_query(
    conn: psycopg.Connection,
    query: str,
    params: Params = None,
) -> list[str]:
    """Run EXPLAIN (ANALYZE, BUFFERS) on a query and return plan lines."""
    with conn.cursor() as cursor:
        cursor.execute(f"EXPLAIN (ANALYZE, BUFFERS) {query}", params)
        return [row[0] for row in cursor.fetchall()]
