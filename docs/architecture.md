# System Architecture & Entity-Relationship Design

This document describes the database schema, layered Python architecture, and transactional invariants implemented in `banking-postgresql`.

## Layered Architecture

```mermaid
flowchart TD
    Caller["CLI / Scripts / Tests"]
    Service["Domain Services\n(customers, accounts, transactions, reports)"]
    DAL["Database Access Layer\n(database/connection.py, database/queries.py)"]
    Driver["Psycopg 3 / SQLAlchemy"]
    PG["PostgreSQL 17"]
    Store["Docker Volume (postgres_data)"]

    Caller --> Service
    Service --> DAL
    DAL --> Driver
    Driver --> PG
    PG --> Store
```

## Entity-Relationship Diagram

```mermaid
erDiagram
    CUSTOMERS ||--o{ ACCOUNTS : owns
    BRANCHES ||--o{ ACCOUNTS : hosts
    ACCOUNT_TYPES ||--o{ ACCOUNTS : classifies
    ACCOUNTS ||--o{ ACCOUNT_ENTRIES : records
    TRANSACTIONS ||--|{ ACCOUNT_ENTRIES : comprises

    CUSTOMERS {
        bigint customer_id PK
        varchar full_name
        varchar email UK
        varchar phone UK
        text address
        date date_of_birth
        timestamptz created_at
    }

    BRANCHES {
        bigint branch_id PK
        varchar branch_name
        varchar branch_code UK
        text address
        timestamptz created_at
    }

    ACCOUNT_TYPES {
        smallint account_type_id PK
        varchar type_name UK
        numeric minimum_balance
    }

    ACCOUNTS {
        bigint account_id PK
        varchar account_number UK
        bigint customer_id FK
        bigint branch_id FK
        smallint account_type_id FK
        numeric balance
        varchar status
        timestamptz created_at
    }

    TRANSACTIONS {
        bigint transaction_id PK
        uuid reference_id UK
        varchar transaction_type
        numeric amount
        varchar status
        text description
        timestamptz created_at
    }

    ACCOUNT_ENTRIES {
        bigint entry_id PK
        bigint transaction_id FK
        bigint account_id FK
        varchar entry_type
        numeric amount
        timestamptz created_at
    }

    AUDIT_LOGS {
        bigint audit_log_id PK
        varchar entity_name
        bigint entity_id
        varchar action
        varchar actor
        jsonb details
        timestamptz created_at
    }
```

## SQL Layer Ordering

`banking_postgresql.setup.setup_db` executes SQL scripts idempotently in this order:

1. `sql/01_schema.sql` — tables and primary/inline constraints.
2. `sql/02_constraints.sql` — additional `CHECK`, `UNIQUE`, and `NOT NULL` constraints.
3. `sql/03_indexes.sql` — B-tree, partial, composite covering (`INCLUDE`), functional, and GIN indexes.
4. `sql/04_functions.sql` — PL/pgSQL integrity, audit, balance, and reconciliation functions.
5. `sql/05_triggers.sql` — immutability, posting validation, minimum balance, deferred ledger balance, and audit triggers.
6. `sql/06_views.sql` — operational and reconciliation views.

`sql/07_analytics.sql` contains read-only analytical and diagnostic queries and is not run during initialization.

## Financial Integrity Guarantees

- **Exact precision:** All monetary values use `NUMERIC(18,2)`.
- **Append-only ledger:** `trg_account_entries_immutable` blocks `UPDATE` and `DELETE` on `account_entries`. Reversals create new offsetting transactions and entries while marking the original transaction `'reversed'`.
- **Deferred ledger balance:** `trg_transactions_ledger_balance` and `trg_account_entries_ledger_balance` run at `COMMIT` to verify completed transfers balance (`SUM(debit) = SUM(credit) = amount`, at least 2 entries) and deposits/withdrawals match their transaction amount.
- **Reconciliation:** `v_ledger_reconciliation` and `reconcile_account_balance()` sum both `'completed'` and `'reversed'` posted entries so stored balances stay reconciled across reversals.
- **Deadlock avoidance:** Transfers lock accounts in ascending `account_id` order using `SELECT ... FOR UPDATE`.
- **Idempotency:** Each transaction requires a unique UUID `reference_id`. Duplicate concurrent inserts use savepoints (`with conn.transaction():`) to catch `UniqueViolation`, re-read the committed record, and either return it or raise `IdempotencyConflictError` if parameters differ.
