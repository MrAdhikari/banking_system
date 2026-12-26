-- =============================================================================
-- 02_constraints.sql
-- Additional integrity constraints complementing sql/01_schema.sql.
--
-- Already enforced inline in 01_schema.sql (not duplicated here):
--   - Primary keys on all tables
--   - Foreign keys (default NO ACTION, preventing accidental cascades):
--       accounts.customer_id      -> customers.customer_id
--       accounts.branch_id        -> branches.branch_id
--       accounts.account_type_id  -> account_types.account_type_id
--       account_entries.transaction_id -> transactions.transaction_id
--       account_entries.account_id     -> accounts.account_id
--   - Unique constraints:
--       customers.email, customers.phone, branches.branch_code,
--       account_types.type_name, accounts.account_number,
--       transactions.reference_id
--   - Value checks:
--       account_types.minimum_balance >= 0
--       accounts.balance >= 0
--       accounts.status IN ('active', 'frozen', 'closed')
--       transactions.amount > 0
--       transactions.transaction_type IN ('deposit', 'withdrawal', 'transfer')
--       transactions.status IN ('pending', 'completed', 'failed', 'reversed')
--       account_entries.entry_type IN ('debit', 'credit')
--       account_entries.amount > 0
--
-- Cross-row invariants (enforced later in 04_functions.sql / 05_triggers.sql):
--   - Ledger balance: SUM(debit) = SUM(credit) for every completed transaction
--   - Account balance >= account_types.minimum_balance (where applicable)
--   - No postings to closed/frozen accounts
--
-- Note: Safe to re-run (idempotent via pg_constraint checks).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Align NOT NULL on audit timestamps with accounts/transactions/account_entries
-- -----------------------------------------------------------------------------
ALTER TABLE customers
    ALTER COLUMN created_at SET NOT NULL;

ALTER TABLE branches
    ALTER COLUMN created_at SET NOT NULL;

-- -----------------------------------------------------------------------------
-- customers
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_customers_full_name_not_blank'
          AND conrelid = 'customers'::regclass
    ) THEN
        ALTER TABLE customers
            ADD CONSTRAINT chk_customers_full_name_not_blank
            CHECK (btrim(full_name) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_customers_email_format'
          AND conrelid = 'customers'::regclass
    ) THEN
        ALTER TABLE customers
            ADD CONSTRAINT chk_customers_email_format
            CHECK (
                email = btrim(email)
                AND email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_customers_phone_format'
          AND conrelid = 'customers'::regclass
    ) THEN
        ALTER TABLE customers
            ADD CONSTRAINT chk_customers_phone_format
            CHECK (
                phone IS NULL
                OR phone ~ '^\+?[0-9][0-9 -]{6,17}[0-9]$'
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_customers_address_not_blank'
          AND conrelid = 'customers'::regclass
    ) THEN
        ALTER TABLE customers
            ADD CONSTRAINT chk_customers_address_not_blank
            CHECK (address IS NULL OR btrim(address) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_customers_dob_range'
          AND conrelid = 'customers'::regclass
    ) THEN
        ALTER TABLE customers
            ADD CONSTRAINT chk_customers_dob_range
            CHECK (
                date_of_birth IS NULL
                OR (
                    date_of_birth >= DATE '1900-01-01'
                    AND date_of_birth <= (created_at AT TIME ZONE 'UTC')::DATE
                )
            );
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- branches
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_branches_name_not_blank'
          AND conrelid = 'branches'::regclass
    ) THEN
        ALTER TABLE branches
            ADD CONSTRAINT chk_branches_name_not_blank
            CHECK (btrim(branch_name) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_branches_code_format'
          AND conrelid = 'branches'::regclass
    ) THEN
        ALTER TABLE branches
            ADD CONSTRAINT chk_branches_code_format
            CHECK (branch_code ~ '^[A-Z0-9][A-Z0-9_-]*$');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_branches_address_not_blank'
          AND conrelid = 'branches'::regclass
    ) THEN
        ALTER TABLE branches
            ADD CONSTRAINT chk_branches_address_not_blank
            CHECK (btrim(address) <> '');
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- account_types
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_account_types_name_not_blank'
          AND conrelid = 'account_types'::regclass
    ) THEN
        ALTER TABLE account_types
            ADD CONSTRAINT chk_account_types_name_not_blank
            CHECK (type_name <> '' AND type_name = btrim(type_name));
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- accounts
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_accounts_number_format'
          AND conrelid = 'accounts'::regclass
    ) THEN
        ALTER TABLE accounts
            ADD CONSTRAINT chk_accounts_number_format
            CHECK (account_number ~ '^[A-Z0-9][A-Z0-9-]{4,29}$');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_accounts_closed_zero_balance'
          AND conrelid = 'accounts'::regclass
    ) THEN
        ALTER TABLE accounts
            ADD CONSTRAINT chk_accounts_closed_zero_balance
            CHECK (status <> 'closed' OR balance = 0);
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- transactions
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_transactions_description_not_blank'
          AND conrelid = 'transactions'::regclass
    ) THEN
        ALTER TABLE transactions
            ADD CONSTRAINT chk_transactions_description_not_blank
            CHECK (description IS NULL OR btrim(description) <> '');
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- account_entries
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_account_entries_tx_account_type'
          AND conrelid = 'account_entries'::regclass
    ) THEN
        ALTER TABLE account_entries
            ADD CONSTRAINT uq_account_entries_tx_account_type
            UNIQUE (transaction_id, account_id, entry_type);
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- audit_logs
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_audit_logs_entity_name_not_blank'
          AND conrelid = 'audit_logs'::regclass
    ) THEN
        ALTER TABLE audit_logs
            ADD CONSTRAINT chk_audit_logs_entity_name_not_blank
            CHECK (btrim(entity_name) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_audit_logs_action_not_blank'
          AND conrelid = 'audit_logs'::regclass
    ) THEN
        ALTER TABLE audit_logs
            ADD CONSTRAINT chk_audit_logs_action_not_blank
            CHECK (btrim(action) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_audit_logs_actor_not_blank'
          AND conrelid = 'audit_logs'::regclass
    ) THEN
        ALTER TABLE audit_logs
            ADD CONSTRAINT chk_audit_logs_actor_not_blank
            CHECK (btrim(actor) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_audit_logs_details_object'
          AND conrelid = 'audit_logs'::regclass
    ) THEN
        ALTER TABLE audit_logs
            ADD CONSTRAINT chk_audit_logs_details_object
            CHECK (jsonb_typeof(details) = 'object');
    END IF;
END
$$;
