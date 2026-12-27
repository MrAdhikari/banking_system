"""Domain exceptions for the banking PostgreSQL application.

These typed exceptions separate expected business-rule failures from driver or
unexpected system errors.  Service functions raise them for invalid input,
missing records, uniqueness conflicts, account status restrictions, insufficient
funds, idempotency mismatches, and ledger integrity problems.
"""


class BankingError(Exception):
    """Base exception for all banking domain errors."""


class NotFoundError(BankingError):
    """Raised when a requested record does not exist."""


class ValidationError(BankingError):
    """Raised when input fails business or format validation."""


class DuplicateResourceError(BankingError):
    """Raised when a unique constraint would be violated."""


class InsufficientFundsError(BankingError):
    """Raised when an account balance cannot cover a debit or minimum balance."""


class AccountStatusError(BankingError):
    """Raised when an operation is disallowed for the account's current status."""


class IdempotencyConflictError(BankingError):
    """Raised when a reused reference_id has mismatched transaction parameters."""


class LedgerIntegrityError(BankingError):
    """Raised when ledger entries fail double-entry or reconciliation checks."""
