-- =============================================================================
-- 06_views.sql
-- Reusable reporting and operational views.
--
-- Note: Safe to re-run (CREATE OR REPLACE VIEW).
-- =============================================================================

-- Account details joined with customer, branch, and account type
CREATE OR REPLACE VIEW v_account_overview AS
SELECT
    a.account_id,
    a.account_number,
    a.customer_id,
    c.full_name AS customer_name,
    c.email AS customer_email,
    a.branch_id,
    b.branch_code,
    b.branch_name,
    a.account_type_id,
    at.type_name AS account_type,
    at.minimum_balance,
    a.balance,
    a.status,
    a.created_at
FROM accounts a
INNER JOIN customers c
    ON c.customer_id = a.customer_id
INNER JOIN branches b
    ON b.branch_id = a.branch_id
INNER JOIN account_types at
    ON at.account_type_id = a.account_type_id;

-- Chronological account ledger with signed amount and running balance
CREATE OR REPLACE VIEW v_account_ledger AS
SELECT
    ae.entry_id,
    ae.transaction_id,
    t.reference_id,
    t.transaction_type,
    t.status AS transaction_status,
    t.description,
    ae.account_id,
    a.account_number,
    ae.entry_type,
    ae.amount,
    CASE
        WHEN ae.entry_type = 'credit' THEN ae.amount
        ELSE -ae.amount
    END::NUMERIC(18,2) AS signed_amount,
    SUM(
        CASE
            WHEN t.status IN ('completed', 'reversed') AND ae.entry_type = 'credit' THEN ae.amount
            WHEN t.status IN ('completed', 'reversed') AND ae.entry_type = 'debit' THEN -ae.amount
            ELSE 0
        END
    ) OVER (
        PARTITION BY ae.account_id
        ORDER BY ae.created_at, ae.entry_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )::NUMERIC(18,2) AS running_balance,
    ae.created_at
FROM account_entries ae
INNER JOIN transactions t
    ON t.transaction_id = ae.transaction_id
INNER JOIN accounts a
    ON a.account_id = ae.account_id;

-- Branch-level account and deposit summary
CREATE OR REPLACE VIEW v_branch_summary AS
SELECT
    b.branch_id,
    b.branch_code,
    b.branch_name,
    COUNT(a.account_id) AS total_accounts,
    COUNT(a.account_id) FILTER (WHERE a.status = 'active') AS active_accounts,
    COUNT(a.account_id) FILTER (WHERE a.status = 'frozen') AS frozen_accounts,
    COUNT(a.account_id) FILTER (WHERE a.status = 'closed') AS closed_accounts,
    COALESCE(SUM(a.balance), 0)::NUMERIC(18,2) AS total_balance
FROM branches b
LEFT JOIN accounts a
    ON a.branch_id = b.branch_id
GROUP BY b.branch_id, b.branch_code, b.branch_name;

-- Daily transaction volume grouped by type and status
CREATE OR REPLACE VIEW v_daily_transaction_summary AS
SELECT
    (created_at AT TIME ZONE 'UTC')::DATE AS transaction_date,
    transaction_type,
    status,
    COUNT(*) AS transaction_count,
    COALESCE(SUM(amount), 0)::NUMERIC(18,2) AS total_amount
FROM transactions
GROUP BY (created_at AT TIME ZONE 'UTC')::DATE, transaction_type, status;

-- System-wide reconciliation comparing stored account balances to completed ledger entries
CREATE OR REPLACE VIEW v_ledger_reconciliation AS
WITH ledger AS (
    SELECT
        ae.account_id,
        COALESCE(
            SUM(
                CASE
                    WHEN ae.entry_type = 'credit' THEN ae.amount
                    ELSE -ae.amount
                END
            ),
            0
        )::NUMERIC(18,2) AS ledger_balance
    FROM account_entries ae
    INNER JOIN transactions t
        ON t.transaction_id = ae.transaction_id
    WHERE t.status IN ('completed', 'reversed')
    GROUP BY ae.account_id
)
SELECT
    a.account_id,
    a.account_number,
    a.status,
    a.balance AS stored_balance,
    COALESCE(l.ledger_balance, 0.00)::NUMERIC(18,2) AS ledger_balance,
    (a.balance - COALESCE(l.ledger_balance, 0.00))::NUMERIC(18,2) AS discrepancy,
    (a.balance = COALESCE(l.ledger_balance, 0.00)) AS is_reconciled
FROM accounts a
LEFT JOIN ledger l
    ON l.account_id = a.account_id;
