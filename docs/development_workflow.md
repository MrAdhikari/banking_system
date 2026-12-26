# Developer Workflow: Building This Banking Database Project

This guide explains how to approach a feature from its requirement through SQL,
Python, and tests. It describes the repository as it exists today; it is not a
proposal to recreate the project from scratch.

## 1. Start with the behavior, not a file

Before coding, write down:

1. **Who uses the feature and what should happen?**
2. **What data is read or changed?**
3. **Which rules must always remain true?**
4. **What should happen on invalid input, duplicates, or database failure?**
5. **How will a test prove the behavior?**

For example, a transfer is not just “subtract from one balance and add to
another.” Its requirements include: both accounts are active, funds and minimum
balance rules are respected, both sides and ledger entries commit together,
retries do not post twice, and competing transfers cannot corrupt balances.
Those requirements determine the code and tests that need to change.

Keep a small feature checklist or issue with each requirement and its matching
test. Treat the checklist as complete only when the test passes and the database
invariant is enforced at the right layer.

## 2. Know where each kind of logic belongs

| Concern | Put it here | Responsibility |
|---|---|---|
| Tables and core relationships | `sql/01_schema.sql` | Entities, columns, data types, primary keys and basic foreign keys |
| Additional data rules | `sql/02_constraints.sql` | Uniqueness and checks that can be expressed as constraints |
| Query performance | `sql/03_indexes.sql` | Indexes justified by actual lookup, join, filtering, or ordering patterns |
| Cross-row database behavior | `sql/04_functions.sql` and `sql/05_triggers.sql` | Reusable PostgreSQL rules and the events that invoke them |
| Reusable database projections | `sql/06_views.sql` | Joined or derived read models used by services and reports |
| Exploratory/diagnostic SQL | `sql/07_analytics.sql` | Manual analysis; this file is not part of automatic schema setup |
| Connection and transaction utilities | `src/banking_postgresql/database/` | Opening connections, transaction context, and generic parameterized query helpers |
| Domain operations | `src/banking_postgresql/<domain>/service.py` | Customer, account, transaction, or report behavior |
| Shared application exceptions | `src/banking_postgresql/exceptions.py` | Clear errors returned by domain operations |
| Behavior and invariant checks | `tests/` | PostgreSQL integration tests, including failure and concurrency cases |

Avoid putting domain rules in a generic query helper, and avoid using Python
alone to enforce an invariant that must hold for every writer to the database.
Python coordinates a use case; PostgreSQL protects persisted data.

## 3. Understand the existing SQL setup order

`src/banking_postgresql/setup/setup_db.py` reads and executes these files in
order:

1. `sql/01_schema.sql`
2. `sql/02_constraints.sql`
3. `sql/03_indexes.sql`
4. `sql/04_functions.sql`
5. `sql/05_triggers.sql`
6. `sql/06_views.sql`

The order expresses dependencies: tables exist before constraints and indexes;
functions exist before triggers call them; views can use the completed schema.
`sql/07_analytics.sql` is deliberately excluded because it contains queries to
run for investigation, not objects required to initialize the application.

When adding a database object, use the narrowest appropriate file and keep its
dependencies in this order. The setup scripts are designed to be rerunnable;
preserve that property. If a change cannot safely be applied by rerunning the
scripts (for example, a destructive or data-transforming schema change), treat
it as a migration problem and plan/test the transition explicitly rather than
assuming the setup script will update existing data.

### What constraints and indexes do

- **Constraints** reject invalid persisted data: for example, a positive
  transaction amount, a valid account status, or a reference to an existing
  customer. Prefer a constraint for a rule that is expressible on a row or
  relationship.
- **Functions and triggers** handle database rules that need to inspect multiple
  rows or react to writes, such as validating balanced ledger entries at commit.
- **Indexes** help PostgreSQL find or order rows faster; they do not enforce
  general business behavior. First identify a real query pattern, then consider
  its filter columns, sort order, selectivity, and existing indexes. Indexes
  also add storage and make writes more expensive, so do not add one just
  because a column exists.
- **Views** provide a reusable read shape. They do not replace the underlying
  tables or the constraints protecting them.

## 4. Trace how a request reaches PostgreSQL

For a normal domain operation, the code path is:

```text
Caller (test or application)
    -> domain service (for example transactions/service.py)
        -> database/queries.py executes parameterized SQL
            -> database/connection.py supplies connection/transaction support
                -> Psycopg 3 -> PostgreSQL tables, constraints, functions/triggers
```

The service owns the meaning of the operation. It validates and normalizes its
inputs, runs the SQL steps in the correct transaction, translates expected
database errors to project exceptions, and returns a useful result. The query
helpers execute SQL and shape rows; they should not decide banking policy.

For example, `transactions/service.py` implements deposits, withdrawals,
transfers, and reversals. It coordinates account locks and balance changes,
records transactions and ledger entries, and relies on database protections
for invariants that must remain true even if another client writes to the
database. `accounts/service.py` handles account setup and status; `customers/`
handles customer operations; `reports/service.py` exposes read-oriented
summaries and reconciliation.

`database/connection.py` is the shared boundary for connection creation and
transaction contexts. The lower-level setup connection helper is used during
initialization. Prefer the existing boundary instead of creating one-off
connections in each new service.

## 5. A practical order for implementing a feature

Use this sequence for a feature that changes data:

1. **Define acceptance criteria.** Include successful behavior, invalid cases,
   expected errors, and any concurrency or retry behavior.
2. **Identify the affected entities and invariant.** Check the existing schema,
   functions, triggers, and views before adding a new object.
3. **Write or update the database layer first.** Add only the required
   columns/constraints/functions/triggers, in the appropriate ordered SQL
   files. Decide whether an existing or new view is needed for reads.
4. **Add the focused SQL-level behavior to the domain service.** Put it in the
   existing domain module when it belongs there; create a new domain package
   only when it represents a distinct responsibility. Use the shared
   connection/query helpers and parameterized SQL.
5. **Keep the operation atomic.** Put all writes that form one business action
   inside one transaction. If it touches multiple accounts, consider locking
   and acquire locks in a consistent order. If requests may be retried, define
   and test an idempotency key.
6. **Translate errors deliberately.** Keep expected conditions (such as
   duplicates, missing records, or insufficient funds) meaningful to callers;
   do not hide unexpected database errors behind a success-shaped result.
7. **Add tests with the feature.** Cover the normal result, a key rejection or
   rollback, and any rule specific to this feature. Add concurrency or
   idempotency tests when the feature makes those guarantees.
8. **Run the relevant checks and inspect the diff.** Verify the behavior, SQL
   ordering, and that no unrelated files were changed.
9. **Update documentation when behavior, setup, or architecture changes.**

For a read-only feature, steps 3 and 5 may be simpler: put its query in the
relevant domain service or view, use a view when the read shape is shared, and
add a test for its filtering, ordering, and boundary cases.

## 6. Example: adding a new transaction behavior

Suppose the goal is to support a new kind of money movement. Work through it
like this:

1. State the expected account changes and ledger representation. Decide what
   makes the operation valid and what an attempted retry means.
2. Check `sql/01_schema.sql` and `sql/02_constraints.sql` for existing
   transaction types, status rules, and ledger constraints. Change the
   constraints only if the new behavior truly changes the data model.
3. Put database-wide ledger rules in `sql/04_functions.sql` and connect them
   with triggers in `sql/05_triggers.sql` if they must apply to every writer.
4. Implement orchestration in `src/banking_postgresql/transactions/service.py`.
   Keep all balance and ledger writes in one transaction; use row locks where
   concurrent changes could affect validation.
5. Add targeted cases in `tests/test_transactions.py`; add to
   `tests/test_concurrency.py` or `tests/test_idempotency.py` if those guarantees
   are relevant. Use the shared PostgreSQL fixtures in `tests/conftest.py`.
6. Check reconciliation as well as the returned result. A successful response
   alone does not prove the ledger and stored balances agree.

This process keeps the use-case steps in Python while keeping durable financial
invariants close to the data they protect.

## 7. How to keep goals and implementation aligned

Use a traceability table while working:

| Requirement | Enforcement location | Proof |
|---|---|---|
| Amount must be positive | Python input validation and database constraint | Invalid-amount test |
| A transfer is all-or-nothing | Domain service transaction | Failure/rollback test |
| No overdraft or minimum-balance violation | Locked service check plus database protection where defined | Insufficient-funds test |
| Ledger must reconcile with account balances | Ledger writes plus database functions/triggers/views | Reconciliation test |
| Retried request is not posted twice | Unique transaction reference and service behavior | Idempotency test |
| Concurrent transfers do not deadlock or overspend | Consistent row-lock ordering and transaction rules | Concurrency test |

This is not a requirement to duplicate every rule in every layer. Put the rule
where it can be enforced reliably, then test through the public operation and,
for critical database invariants, test that the database rejects invalid writes
too. Existing test modules are organized around these concerns:
`test_customers.py`, `test_accounts.py`, `test_transactions.py`,
`test_integrity.py`, `test_idempotency.py`, and `test_concurrency.py`.

## 8. Local development and verification loop

The tests are PostgreSQL integration tests, not isolated mocks. Start the
configured database and initialize the schema before relying on them:

```bash
uv sync
docker compose up -d
uv run python -m banking_postgresql.setup.setup_db
uv run pytest
uv run ruff check .
```

The test fixtures also initialize the schema and clear test tables between
tests. Use the project test database only: `tests/conftest.py` truncates its
tables and resets identity values. Never point those tests at data you need to
keep.

For a focused loop, run the relevant test module first, then the full test suite
after changes to shared SQL, transaction handling, or common services. When
performance is the goal, establish a baseline and compare `EXPLAIN ANALYZE`
plans and timings; do not infer success solely from the presence of an index.

Keep credentials in the ignored local `.env`, use `.env.example` for safe
variable names/placeholders, and never add real secrets to source or docs.

## 9. What is already here, and what to do next

The repository already contains schema/setup SQL, connection and query helpers,
customer/account/transaction/report services, and integration tests for core
banking behavior. Start by reading the relevant service, its tests, and the SQL
objects it uses; extend those patterns instead of creating a parallel
implementation.

The README roadmap is useful for learning themes, but verify current status in
the source and tests: a roadmap label can lag behind implemented code. Choose
the next task by a concrete gap, such as an untested requirement, an operational
capability, or a measured performance issue. Keep optional extensions (such as
an API or dashboard) behind completion and verification of the database
guarantees they depend on.
