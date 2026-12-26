-- =============================================================================
-- 03_indexes.sql
-- Targeted indexes for banking query patterns and foreign key joins.
--
-- Note: Unique constraints in 01_schema.sql and 02_constraints.sql already create
-- backing B-tree indexes (including uq_account_entries_tx_account_type which
-- leads with transaction_id), so redundant single-column indexes are omitted.
-- Safe to re-run (idempotent).
-- =============================================================================

-- customers: case-insensitive email uniqueness
CREATE UNIQUE INDEX IF NOT EXISTS uq_customers_email_lower
    ON customers (lower(email));

-- accounts: foreign key lookups and active-account listings
CREATE INDEX IF NOT EXISTS idx_accounts_customer_id
    ON accounts (customer_id);

CREATE INDEX IF NOT EXISTS idx_accounts_branch_id
    ON accounts (branch_id);

CREATE INDEX IF NOT EXISTS idx_accounts_account_type_id
    ON accounts (account_type_id);

CREATE INDEX IF NOT EXISTS idx_accounts_active_customer
    ON accounts (customer_id, created_at DESC)
    WHERE status = 'active';

-- transactions: status/type timelines and pending queue lookup
CREATE INDEX IF NOT EXISTS idx_transactions_status_created_at
    ON transactions (status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_transactions_type_created_at
    ON transactions (transaction_type, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_transactions_pending_created_at
    ON transactions (created_at)
    WHERE status = 'pending';

-- account_entries: covering index for fast account statement / ledger queries
CREATE INDEX IF NOT EXISTS idx_account_entries_account_created_at
    ON account_entries (account_id, created_at DESC, entry_id DESC)
    INCLUDE (entry_type, amount, transaction_id);

-- audit_logs: entity history, recent logs, and JSONB payload search
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity
    ON audit_logs (entity_name, entity_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at
    ON audit_logs (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_details_gin
    ON audit_logs USING GIN (details);
