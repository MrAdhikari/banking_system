# Performance Analysis Guide

This document outlines the indexing strategy and how to benchmark query plans as the dataset grows.

## Index Strategy (`sql/03_indexes.sql`)

| Index | Type | Target Query Pattern |
|---|---|---|
| `uq_customers_email_lower` | Unique functional B-tree | Case-insensitive email uniqueness & lookup |
| `idx_accounts_customer_id` | B-tree | Fetching all accounts for a customer |
| `idx_accounts_branch_id` | B-tree | Branch-level aggregations & lookups |
| `idx_accounts_account_type_id` | B-tree | Filtering accounts by type |
| `idx_accounts_active_customer` | Partial composite B-tree | Active accounts per customer ordered newest-first |
| `idx_transactions_status_created_at` | Composite B-tree | Transaction status timelines |
| `idx_transactions_type_created_at` | Composite B-tree | Type-specific transaction reporting |
| `idx_transactions_pending_created_at` | Partial B-tree | Monitoring pending transactions |
| `idx_account_entries_account_created_at` | Covering B-tree (`INCLUDE`) | Paginated account statements (enables index-only scans) |
| `idx_audit_logs_entity` | Composite B-tree | Entity audit trail lookup |
| `idx_audit_logs_created_at` | B-tree | Recent audit activity |
| `idx_audit_logs_details_gin` | GIN | Filtering on JSONB keys/values in `audit_logs.details` |

Single-column indexes already covered by `UNIQUE` constraints (such as `transactions.reference_id` and the leading `transaction_id` column of `uq_account_entries_tx_account_type`) are intentionally omitted to reduce write amplification.

## Running Benchmarks

1. Seed synthetic data:
   ```bash
   uv run python scripts/generate_data.py --branches 10 --customers 1000 --accounts 2000 --operations 10000
   ```
2. Update planner statistics:
   ```bash
   docker exec -it banking_postgres psql -U banking_admin -d banking_db -c "ANALYZE;"
   ```
3. Run the benchmark script:
   ```bash
   uv run python scripts/benchmark.py --iterations 20
   ```
4. Inspect table/index usage and autovacuum state using the diagnostic queries in `sql/07_analytics.sql`.

## Recording Measurements

Record benchmark observations here as dataset sizes scale (e.g., 10K, 100K, 1M rows):

| Workload | Rows | Scan Type | Median (ms) | Shared Buffers (Hit/Read) | Notes |
|---|---|---|---|---|---|
| Active accounts by customer | — | — | — | — | Run `benchmark.py` to populate |
| Recent ledger entries for account | — | — | — | — | Run `benchmark.py` to populate |
| Branch summary view | — | — | — | — | Run `benchmark.py` to populate |
| Full ledger reconciliation | — | — | — | — | Run `benchmark.py` to populate |
