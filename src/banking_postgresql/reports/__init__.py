"""Public exports for reporting and PostgreSQL diagnostics.

This package exposes summaries, reconciliation and audit reports, account
reconciliation, top-customer reporting, and EXPLAIN plan helpers.
"""

from .service import (
    explain_query,
    get_audit_logs,
    get_branch_summary,
    get_daily_transaction_summary,
    get_ledger_reconciliation,
    get_top_customers,
    reconcile_account,
)

__all__ = [
    "explain_query",
    "get_audit_logs",
    "get_branch_summary",
    "get_daily_transaction_summary",
    "get_ledger_reconciliation",
    "get_top_customers",
    "reconcile_account",
]
