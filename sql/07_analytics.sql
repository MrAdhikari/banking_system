-- =============================================================================
-- 07_analytics.sql
-- Read-only analytical, reconciliation, and PostgreSQL diagnostic queries.
-- Not executed by setup_db.py; run selectively in psql for exploration.
-- =============================================================================

-- 1. Top 10 customers by total combined balance
SELECT
    c.customer_id,
    c.full_name,
    COUNT(a.account_id) AS account_count,
    COALESCE(SUM(a.balance), 0)::NUMERIC(18,2) AS total_balance,
    DENSE_RANK() OVER (ORDER BY COALESCE(SUM(a.balance), 0) DESC) AS balance_rank
FROM customers c
LEFT JOIN accounts a
    ON a.customer_id = c.customer_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_balance DESC
LIMIT 10;

-- 2. Branch share of total deposits
SELECT
    branch_code,
    branch_name,
    total_accounts,
    active_accounts,
    total_balance,
    ROUND(
        CASE
            WHEN SUM(total_balance) OVER () = 0 THEN 0
            ELSE (total_balance / SUM(total_balance) OVER ()) * 100
        END,
        2
    ) AS balance_share_pct
FROM v_branch_summary
ORDER BY total_balance DESC;

-- 3. Monthly completed transaction volume with month-over-month change
WITH monthly AS (
    SELECT
        DATE_TRUNC('month', created_at AT TIME ZONE 'UTC')::DATE AS month_start,
        transaction_type,
        COUNT(*) AS tx_count,
        SUM(amount)::NUMERIC(18,2) AS total_amount
    FROM transactions
    WHERE status = 'completed'
    GROUP BY DATE_TRUNC('month', created_at AT TIME ZONE 'UTC')::DATE, transaction_type
)
SELECT
    month_start,
    transaction_type,
    tx_count,
    total_amount,
    LAG(total_amount) OVER (
        PARTITION BY transaction_type
        ORDER BY month_start
    ) AS prev_month_amount,
    (
        total_amount - COALESCE(
            LAG(total_amount) OVER (
                PARTITION BY transaction_type
                ORDER BY month_start
            ),
            0
        )
    )::NUMERIC(18,2) AS mom_delta
FROM monthly
ORDER BY month_start DESC, transaction_type;

-- 4. Detect any balance vs. ledger discrepancies
SELECT *
FROM v_ledger_reconciliation
WHERE NOT is_reconciled
ORDER BY ABS(discrepancy) DESC;

-- 5. Active accounts currently at or within 10% above minimum balance
SELECT
    account_id,
    account_number,
    customer_name,
    account_type,
    balance,
    minimum_balance
FROM v_account_overview
WHERE status = 'active'
  AND minimum_balance > 0
  AND balance <= minimum_balance * 1.10
ORDER BY (balance - minimum_balance) ASC;

-- 6. Sample EXPLAIN ANALYZE queries for indexing analysis
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM accounts
WHERE customer_id = 1;

EXPLAIN (ANALYZE, BUFFERS)
SELECT entry_id, transaction_id, entry_type, amount, created_at
FROM account_entries
WHERE account_id = 1
ORDER BY created_at DESC, entry_id DESC
LIMIT 20;

-- 7. Table and index storage & usage statistics
SELECT
    relname AS table_name,
    n_live_tup AS live_rows,
    n_dead_tup AS dead_rows,
    pg_size_pretty(pg_total_relation_size(relid)) AS total_size,
    last_autovacuum,
    last_autoanalyze
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC;

SELECT
    relname AS table_name,
    indexrelname AS index_name,
    idx_scan,
    idx_tup_read,
    idx_tup_fetch,
    pg_size_pretty(pg_relation_size(indexrelid)) AS index_size
FROM pg_stat_user_indexes
ORDER BY idx_scan DESC, pg_relation_size(indexrelid) DESC;
