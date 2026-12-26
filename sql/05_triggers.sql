-- =============================================================================
-- 05_triggers.sql
-- Triggers wiring integrity and audit functions from 04_functions.sql.
--
-- Note: Safe to re-run (DROP TRIGGER IF EXISTS before CREATE).
-- =============================================================================

-- Append-only enforcement on account_entries
DROP TRIGGER IF EXISTS trg_account_entries_immutable ON account_entries;
CREATE TRIGGER trg_account_entries_immutable
    BEFORE UPDATE OR DELETE ON account_entries
    FOR EACH ROW
    EXECUTE FUNCTION prevent_ledger_mutation();

-- Block ledger postings to frozen or closed accounts
DROP TRIGGER IF EXISTS trg_account_entries_active_account ON account_entries;
CREATE TRIGGER trg_account_entries_active_account
    BEFORE INSERT ON account_entries
    FOR EACH ROW
    EXECUTE FUNCTION validate_account_entry_posting();

-- Enforce minimum balance on open accounts when balance decreases
DROP TRIGGER IF EXISTS trg_accounts_minimum_balance ON accounts;
CREATE TRIGGER trg_accounts_minimum_balance
    BEFORE UPDATE OF balance ON accounts
    FOR EACH ROW
    EXECUTE FUNCTION validate_account_minimum_balance();

-- Deferred constraint triggers validating completed transaction ledger balance
DROP TRIGGER IF EXISTS trg_transactions_ledger_balance ON transactions;
CREATE CONSTRAINT TRIGGER trg_transactions_ledger_balance
    AFTER INSERT OR UPDATE OF status, amount, transaction_type ON transactions
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION validate_transaction_ledger_balance();

DROP TRIGGER IF EXISTS trg_account_entries_ledger_balance ON account_entries;
CREATE CONSTRAINT TRIGGER trg_account_entries_ledger_balance
    AFTER INSERT ON account_entries
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION validate_transaction_ledger_balance();

-- Audit logging triggers
DROP TRIGGER IF EXISTS trg_audit_customers ON customers;
CREATE TRIGGER trg_audit_customers
    AFTER INSERT OR UPDATE ON customers
    FOR EACH ROW
    EXECUTE FUNCTION log_audit_event();

DROP TRIGGER IF EXISTS trg_audit_accounts ON accounts;
CREATE TRIGGER trg_audit_accounts
    AFTER INSERT OR UPDATE OF status, branch_id, account_type_id ON accounts
    FOR EACH ROW
    EXECUTE FUNCTION log_audit_event();

DROP TRIGGER IF EXISTS trg_audit_transactions ON transactions;
CREATE TRIGGER trg_audit_transactions
    AFTER INSERT OR UPDATE OF status ON transactions
    FOR EACH ROW
    EXECUTE FUNCTION log_audit_event();
