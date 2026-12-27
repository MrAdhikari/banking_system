
-- =============================================================================
-- 01_schema.sql
-- Defines the base relational tables and primary financial entities.
--
-- Creates customers and branches, account types and accounts, transactions,
-- double-entry account ledger entries, and audit log records.  This file also
-- establishes primary keys, foreign-key relationships, uniqueness constraints,
-- basic status and amount checks, and NUMERIC/TIMESTAMPTZ financial types.
-- It is intended to be run before 02_constraints.sql through 06_views.sql.
-- =============================================================================

CREATE TABLE if not exists customers (
    customer_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    phone VARCHAR(20) UNIQUE,
    address TEXT,
    date_of_birth DATE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE if not exists branches (
    branch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    branch_name VARCHAR(100) NOT NULL,
    branch_code VARCHAR(20) UNIQUE NOT NULL,
    address TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE if not exists account_types (
    account_type_id SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_name VARCHAR(30) UNIQUE NOT NULL,
    minimum_balance NUMERIC(18,2) NOT NULL DEFAULT 0,

    CHECK (minimum_balance >= 0)
);

CREATE TABLE if not exists accounts (
    account_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    account_number VARCHAR(30) UNIQUE NOT NULL,

    customer_id BIGINT NOT NULL
        REFERENCES customers(customer_id),

    branch_id BIGINT NOT NULL
        REFERENCES branches(branch_id),

    account_type_id SMALLINT NOT NULL
        REFERENCES account_types(account_type_id),

    balance NUMERIC(18,2) NOT NULL DEFAULT 0,

    status VARCHAR(20) NOT NULL DEFAULT 'active',

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (balance >= 0),

    CHECK (status IN ('active', 'frozen', 'closed'))
);

CREATE TABLE if not exists transactions (
    transaction_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    reference_id UUID UNIQUE NOT NULL,

    transaction_type VARCHAR(20) NOT NULL,

    amount NUMERIC(18,2) NOT NULL,

    status VARCHAR(20) NOT NULL DEFAULT 'pending',

    description TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (amount > 0),

    CHECK (
        transaction_type IN (
            'deposit',
            'withdrawal',
            'transfer'
        )
    ),

    CHECK (
        status IN (
            'pending',
            'completed',
            'failed',
            'reversed'
        )
    )
);

CREATE TABLE if not exists account_entries (
    entry_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    transaction_id BIGINT NOT NULL
        REFERENCES transactions(transaction_id),

    account_id BIGINT NOT NULL
        REFERENCES accounts(account_id),

    entry_type VARCHAR(10) NOT NULL,

    amount NUMERIC(18,2) NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (entry_type IN ('debit', 'credit')),

    CHECK (amount > 0)
);

CREATE TABLE if not exists audit_logs (
    audit_log_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity_name VARCHAR(50) NOT NULL,
    entity_id BIGINT,
    action VARCHAR(50) NOT NULL,
    actor VARCHAR(100) NOT NULL DEFAULT current_user,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
