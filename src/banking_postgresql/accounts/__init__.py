"""Public exports for account, branch, and account-type operations.

This package interface exposes the account service functions without requiring
callers to import banking_postgresql.accounts.service directly.
"""

from .service import (
    create_account,
    create_account_type,
    create_branch,
    get_account,
    get_account_balance,
    get_account_by_number,
    get_account_type,
    get_branch,
    list_account_types,
    list_branches,
    list_customer_accounts,
    update_account_status,
)

__all__ = [
    "create_account",
    "create_account_type",
    "create_branch",
    "get_account",
    "get_account_balance",
    "get_account_by_number",
    "get_account_type",
    "get_branch",
    "list_account_types",
    "list_branches",
    "list_customer_accounts",
    "update_account_status",
]
