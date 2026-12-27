"""Benchmark representative banking queries using EXPLAIN (ANALYZE, BUFFERS).

This script samples active-account and recent-ledger workloads plus reporting and
reconciliation views.  It measures minimum, median, and maximum latency over a
configurable iteration count and displays PostgreSQL plans, actual rows, and buffer
information to support index and query tuning.

Usage:
    uv run python scripts/benchmark.py --iterations 10
"""

from __future__ import annotations

import argparse
import statistics
import time

from banking_postgresql.database import get_connection
from banking_postgresql.reports import explain_query


def time_query(query: str, params: tuple[object, ...] | None, iterations: int) -> tuple[float, float, float]:
    """Return (min_ms, median_ms, max_ms) over ``iterations`` executions."""
    timings_ms: list[float] = []
    with get_connection() as conn, conn.cursor() as cur:
        for _ in range(iterations):
            start = time.perf_counter()
            cur.execute(query, params)
            cur.fetchall()
            timings_ms.append((time.perf_counter() - start) * 1000)
    return min(timings_ms), statistics.median(timings_ms), max(timings_ms)


def run_benchmarks(iterations: int) -> None:
    """Measure key read queries and print their EXPLAIN ANALYZE plans."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT customer_id FROM customers ORDER BY customer_id LIMIT 1")
            customer_row = cur.fetchone()
            cur.execute("SELECT account_id FROM accounts ORDER BY account_id LIMIT 1")
            account_row = cur.fetchone()

        sample_customer_id = customer_row[0] if customer_row else 1
        sample_account_id = account_row[0] if account_row else 1

        workloads: list[tuple[str, str, tuple[object, ...] | None]] = [
            (
                "Active accounts by customer",
                "SELECT * FROM accounts WHERE customer_id = %s AND status = 'active'",
                (sample_customer_id,),
            ),
            (
                "Recent ledger entries for account",
                """
                SELECT entry_id, transaction_id, entry_type, amount, created_at
                FROM account_entries
                WHERE account_id = %s
                ORDER BY created_at DESC, entry_id DESC
                LIMIT 20
                """,
                (sample_account_id,),
            ),
            (
                "Branch summary view",
                "SELECT * FROM v_branch_summary",
                None,
            ),
            (
                "Full ledger reconciliation check",
                "SELECT * FROM v_ledger_reconciliation WHERE NOT is_reconciled",
                None,
            ),
        ]

        print(f"Running {iterations} iterations per query...\n")
        for label, query, params in workloads:
            min_ms, med_ms, max_ms = time_query(query, params, iterations)
            print(f"=== {label} ===")
            print(f"Latency (ms): min={min_ms:.3f}  median={med_ms:.3f}  max={max_ms:.3f}")
            print("Plan:")
            for line in explain_query(conn, query, params):
                print(f"  {line}")
            print()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark banking PostgreSQL queries.")
    parser.add_argument("--iterations", type=int, default=10)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_benchmarks(args.iterations)
