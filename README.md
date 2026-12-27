# Banking System — PostgreSQL Database Engineering

A hands-on database engineering project focused on designing, implementing, and optimizing a transactional banking database using **PostgreSQL, Python, and Docker**.

The project explores relational database design, financial data integrity, ACID transactions, concurrency control, query optimization, database administration, and reliable data operations.

> **Project status:** Completed 
> **Primary focus:** PostgreSQL and Relational Database Engineering  
> **Application language:** Python 3.13  
> **Database:** PostgreSQL 17

---

## 1. Project Motivation

The objective of this project is to develop a deeper understanding of PostgreSQL beyond writing SQL queries.

Knowing SQL commands and performing complex queries are important database skills, but working with a production-oriented database requires understanding how data is structured, stored, accessed, protected, and maintained.

This project approaches PostgreSQL from a database engineering perspective.

Rather than simply building a banking application, the goal is to understand the underlying database mechanisms that make financial systems reliable.

### Why a Banking System?

A banking system provides an interesting environment for exploring database engineering because financial operations require strict data integrity and consistency.

Consider a simple money transfer:

- Account A transfers NPR 5,000 to Account B.
- The amount must be deducted from Account A.
- The same amount must be credited to Account B.
- Both operations must succeed together.
- If either operation fails, the entire transaction must be rolled back.
- Concurrent transactions must not produce incorrect balances.
- Retrying a request must not execute the same transfer twice.

These requirements introduce several important database engineering concepts.

### Core Learning Objectives

1. Design normalized relational database schemas.
2. Understand primary keys, foreign keys, constraints, and referential integrity.
3. Implement ACID-compliant database transactions.
4. Understand PostgreSQL MVCC and concurrency control.
5. Implement row-level locking and handle deadlocks.
6. Build reliable financial operations using Python and PostgreSQL.
7. Implement idempotent operations and prevent duplicate transactions.
8. Understand indexing and query execution plans.
9. Analyze and optimize database performance.
10. Explore PostgreSQL administration, backup, recovery, and monitoring.

---

## 2. Project Scope

The system will simulate the database layer of a banking application.

### Functional Requirements

| Module | Functionality |
|---|---|
| Customer Management | Register, retrieve, and manage customers |
| Branch Management | Maintain bank branch information |
| Account Management | Create and manage customer accounts |
| Account Types | Support savings, current, and other account types |
| Deposits | Deposit funds into accounts |
| Withdrawals | Withdraw funds with balance validation |
| Transfers | Transfer funds between accounts |
| Transaction History | Maintain financial transaction records |
| Ledger | Record debit and credit entries |
| Audit | Maintain records of important operations |
| Reporting | Generate transaction and account reports |

### Non-Functional Requirements

- Financial consistency.
- Referential integrity.
- Transaction atomicity.
- Concurrency safety.
- Reliable error handling.
- Idempotent operations.
- Query performance.
- Maintainability.
- Testability.

---

## 3. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.13 | Application and business logic |
| PostgreSQL 17 | Relational database |
| Docker | Database containerization |
| Docker Compose | Database service orchestration |
| uv | Python dependency and environment management |
| Psycopg 3 | PostgreSQL connectivity |
| SQLAlchemy | Python database toolkit |
| pytest | Automated testing |
| Ruff | Python linting and formatting |
| Git | Version control |

### Why PostgreSQL?

PostgreSQL is an advanced open-source relational database management system that provides:

- ACID transactions.
- MVCC (Multi-Version Concurrency Control).
- Multiple indexing strategies.
- Advanced query optimization.
- JSON and JSONB support.
- Table partitioning.
- Replication.
- Strong data integrity mechanisms.
- Extensive monitoring and administration capabilities.

### Why Docker?

PostgreSQL runs inside a Docker container rather than being installed directly on the host operating system.

Benefits:

- Isolated database environment.
- Reproducible setup.
- Easy database lifecycle management.
- Persistent storage through Docker volumes.
- Consistent development environment.

### Why uv?

`uv` manages the Python environment and dependencies at the project level.

This prevents dependency conflicts with globally installed Python packages.

---

## 4. System Architecture

The project follows a layered architecture.

```text
              Developer / Application
                       |
                       v
              Python Application
                       |
             Business Logic Layer
                       |
                       v
              Database Access Layer
                       |
                Psycopg 3 Driver
                       |
                       v
                PostgreSQL
                       |
          +------------+------------+
          |            |            |
       Tables       Indexes      Constraints
          |            |            |
          +------------+------------+
                       |
                 Persistent Data
                  Docker Volume
```

### Layer Responsibilities

**1. Application Layer**

Python handles application-level operations:

- Accepting requests.
- Validating input.
- Applying business rules.
- Managing transaction workflows.
- Handling exceptions.

**2. Database Access Layer**

Responsible for communicating with PostgreSQL.

- Executing parameterized SQL.
- Retrieving query results.
- Managing database connections.
- Coordinating transactions.

**3. Database Layer**

PostgreSQL handles:

- Data persistence.
- Constraint enforcement.
- Transaction management.
- Locking and concurrency.
- Query execution.
- Data consistency.

---

## 5. Database Design

The database will use a relational model.

### Core Entities

| Entity | Description |
|---|---|
| Customers | Stores customer information |
| Branches | Stores bank branch information |
| Account Types | Defines available account categories |
| Accounts | Stores customer account information |
| Transactions | Records business-level financial operations |
| Account Entries | Stores individual debit and credit ledger entries |
| Audit Logs | Maintains records of important system activities |

### Conceptual Relationships

```text
CUSTOMERS
    |
    | 1:N
    |
ACCOUNTS
    |
    | N:1
    |
BRANCHES

ACCOUNTS
    |
    | N:1
    |
ACCOUNT_TYPES

TRANSACTIONS
    |
    | 1:N
    |
ACCOUNT_ENTRIES
    |
    | N:1
    |
ACCOUNTS
```

### Important Database Design Decisions

**Primary and Foreign Keys**

Primary keys uniquely identify records. Foreign keys maintain relationships between entities and enforce referential integrity.

**Normalization**

The schema will follow relational database normalization principles to reduce unnecessary redundancy and update anomalies.

**Financial Precision**

Financial amounts will use PostgreSQL `NUMERIC` rather than floating-point data types to avoid floating-point precision errors.

**Timestamps**

`TIMESTAMPTZ` will be used for important timestamps.

**Ledger-Based Accounting**

Financial transactions will be represented using debit and credit entries.

For a completed transfer:

| Account | Entry |
|---|---:|
| Source Account | Debit NPR 5,000 |
| Destination Account | Credit NPR 5,000 |
| Net movement | NPR 0 |

The total debit amount must equal the total credit amount for each completed financial transaction.

The ledger will serve as the financial source of truth, while account balances will be maintained as current account state.

---

## 6. Project Structure

The following represents the intended project organization as development progresses.

```text
banking-postgresql/
│
├── .venv/
│
├── sql/
│   ├── 01_schema.sql
│   ├── 02_constraints.sql
│   ├── 03_indexes.sql
│   ├── 04_functions.sql
│   ├── 05_triggers.sql
│   ├── 06_views.sql
│   └── 07_analytics.sql
│
├── src/
│   └── banking_postgresql/
│       │
│       ├── __init__.py
│       │
│       ├── setup/
│       │   ├── __init__.py
│       │   ├── connection_db.py
│       │   └── setup_db.py
│       │
│       ├── database/
│       │   ├── __init__.py
│       │   ├── connection.py
│       │   └── queries.py
│       │
│       ├── customers/
│       │   └── ...
│       │
│       ├── accounts/
│       │   └── ...
│       │
│       ├── transactions/
│       │   └── ...
│       │
│       └── reports/
│           └── ...
│
├── tests/
│   ├── test_customers.py
│   ├── test_accounts.py
│   ├── test_transactions.py
│   ├── test_concurrency.py
│   ├── test_idempotency.py
│   └── test_integrity.py
│
├── scripts/
│   ├── generate_data.py
│   └── benchmark.py
│
├── docs/
│   ├── er_diagram.png
│   ├── architecture.md
│   └── performance_analysis.md
│
├── .env
├── .env.example
├── .gitignore
├── .python-version
├── compose.yaml
├── pyproject.toml
├── uv.lock
└── README.md
```

*Note: This is the target structure, not a claim that every directory and module has already been implemented.*

### File Guide

#### Python code files

| File | Purpose |
|---|---|
| `src/banking_postgresql/__init__.py` | Defines the package entry-point command. |
| `src/banking_postgresql/exceptions.py` | Defines domain exceptions for not-found, validation, duplicate, balance, status, idempotency, and ledger errors. |
| `src/banking_postgresql/setup/connection_db.py` | Loads `.env` and creates direct Psycopg database connections. |
| `src/banking_postgresql/setup/setup_db.py` | Runs the numbered SQL setup files to initialize the database. |
| `src/banking_postgresql/database/connection.py` | Builds connections and SQLAlchemy engines, and provides transaction context management. |
| `src/banking_postgresql/database/queries.py` | Provides parameterized helpers for fetching one row, fetching rows, and executing statements. |
| `src/banking_postgresql/customers/service.py` | Implements customer create, read, update, listing, and delete operations. |
| `src/banking_postgresql/accounts/service.py` | Implements branches, account types, accounts, status changes, and balance lookup. |
| `src/banking_postgresql/transactions/service.py` | Implements deposits, withdrawals, transfers, reversals, idempotency, locking, and history. |
| `src/banking_postgresql/reports/service.py` | Builds summaries and reconciliation reports and returns PostgreSQL query plans. |
| `src/banking_postgresql/{accounts,customers,database,reports,setup,transactions}/__init__.py` | Expose package modules and re-export their public service functions and types. |
| `scripts/generate_data.py` | Seeds branches, customers, accounts, and sample financial operations for testing. |
| `scripts/benchmark.py` | Times representative queries and prints `EXPLAIN (ANALYZE, BUFFERS)` plans. |

#### SQL files

| File | Purpose |
|---|---|
| `sql/01_schema.sql` | Creates the base tables, primary keys, foreign keys, and core value constraints. |
| `sql/02_constraints.sql` | Adds checks and deferred validation rules for stronger cross-field and cross-row integrity. |
| `sql/03_indexes.sql` | Creates B-tree, partial, composite, and GIN indexes for common access patterns. |
| `sql/04_functions.sql` | Defines trigger helpers and functions for ledger validation, balance lookup, and reconciliation. |
| `sql/05_triggers.sql` | Adds protection against ledger mutation, invalid postings, minimum-balance breaches, and missing audits. |
| `sql/06_views.sql` | Defines account, ledger, branch, daily-summary, and reconciliation reporting views. |
| `sql/07_analytics.sql` | Provides read-only analytics, discrepancy detection, and EXPLAIN/storage diagnostic queries. |

#### Tests

| File | Purpose |
|---|---|
| `tests/conftest.py` | Configures the test database connection and shared database fixtures. |
| `tests/test_customers.py` | Tests customer validation and CRUD behavior. |
| `tests/test_accounts.py` | Tests account creation, opening balances, uniqueness, status changes, and audit logs. |
| `tests/test_transactions.py` | Tests deposits, withdrawals, transfers, reversals, and ledger reconciliation. |
| `tests/test_concurrency.py` | Tests concurrent withdrawals and transfers for overdraw and deadlock safety. |
| `tests/test_idempotency.py` | Tests duplicate and concurrent requests that must execute only once. |
| `tests/test_integrity.py` | Tests constraints, frozen accounts, immutable ledger entries, and audit integrity. |

### Directory Responsibilities

| Directory | Responsibility |
|---|---|
| `sql/` | Database schema, constraints, indexes, functions and views |
| `src/` | Python application source code |
| `setup/` | Initial database setup and schema execution |
| `database/` | Connection management and database access |
| `customers/` | Customer-related operations |
| `accounts/` | Account-related operations |
| `transactions/` | Deposits, withdrawals and transfers |
| `reports/` | Analytical queries and reports |
| `tests/` | Automated testing |
| `scripts/` | Data generation and benchmarking |
| `docs/` | Architecture and technical documentation |

---

## 7. Development Environment Setup

### Prerequisites

- macOS, Linux, or Windows with WSL2.
- Docker Desktop or Docker Engine.
- Docker Compose.
- Python 3.13.
- uv.
- Git.

### Step 1: Clone the Repository

```bash
git clone <repository-url>

cd banking-postgresql
```

### Step 2: Initialize Python Environment

```bash
uv sync
```

This creates or synchronizes the project-specific virtual environment.

### Step 3: Configure Environment Variables

Create a `.env` file:

```env
POSTGRES_DB=banking_db
POSTGRES_USER=banking_admin
POSTGRES_PASSWORD=your_local_password
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

Never commit `.env` to version control.

### Step 4: Start PostgreSQL

```bash
docker compose up -d
```

Verify:

```bash
docker compose ps
```

Check logs:

```bash
docker compose logs postgres
```

### Step 5: Connect to PostgreSQL

```bash
docker exec -it banking_postgres \
  psql -U banking_admin -d banking_db
```

Check the database:

```sql
SELECT version();

SELECT current_database();

SELECT current_user;

\dt
```

### Step 6: Initialize Database Schema

Once the schema SQL and setup module are implemented:

```bash
uv run python -m banking_postgresql.setup.setup_db
```

The actual module invocation may depend on the final package configuration.

---

## 8. Core Database Engineering Concepts

This project will progressively explore the following PostgreSQL concepts.

### 8.1 Relational Database Design

- Entity Relationship Diagrams.
- Primary and Foreign Keys.
- Normalization.
- Referential Integrity.
- Unique Constraints.
- Check Constraints.
- Default Values.
- Appropriate Data Types.

### 8.2 Transactions and ACID

PostgreSQL supports ACID transaction properties.

| Property | Meaning |
|---|---|
| Atomicity | All operations succeed or none do |
| Consistency | Database constraints and invariants remain satisfied |
| Isolation | Concurrent transactions are coordinated |
| Durability | Committed changes survive failures under the configured durability guarantees |

The project will implement financial operations using database transactions.

Example:

```sql
BEGIN;

-- Lock source and destination accounts
-- Validate account balances
-- Update account balances
-- Insert transaction record
-- Insert debit and credit entries

COMMIT;
```

If an operation fails:

```sql
ROLLBACK;
```

Python will orchestrate these operations using a single database connection and transaction context.

### 8.3 MVCC and Concurrency Control

PostgreSQL uses Multi-Version Concurrency Control (MVCC).

The project will explore:

- Row versions.
- Transaction visibility.
- Transaction snapshots.
- Row-level locks.
- Table-level locks.
- Transaction isolation levels.
- Deadlocks.
- Concurrent updates.

Important SQL mechanisms:

```sql
SELECT *
FROM accounts
WHERE account_id = 101
FOR UPDATE;
```

```sql
BEGIN;
```

```sql
COMMIT;
```

```sql
ROLLBACK;
```

### 8.4 Idempotency

A financial request must not execute twice simply because an application retries after a network failure.

The project will explore:

- Unique transaction references.
- Database uniqueness constraints.
- `INSERT ... ON CONFLICT`.
- Safe retry strategies.
- Transaction status management.

### 8.5 Indexing and Query Optimization

Planned indexing topics:

- B-tree indexes.
- Hash indexes.
- GIN indexes.
- GiST indexes.
- Composite indexes.
- Partial indexes.
- Covering indexes.
- Index selectivity.
- Sequential scans.
- Index scans.
- Query planner statistics.

Query analysis:

```sql
EXPLAIN ANALYZE
SELECT *
FROM accounts
WHERE customer_id = 100;
```

The objective is to understand query execution plans and measure optimization improvements rather than adding indexes indiscriminately.

### 8.6 PostgreSQL Internals

The project will also investigate:

- Database clusters.
- Schemas.
- Heap storage.
- Pages and tuples.
- WAL (Write-Ahead Logging).
- Shared buffers.
- TOAST.
- VACUUM.
- AUTOVACUUM.
- ANALYZE.

### 8.7 Database Administration

Operational topics include:

- Roles and permissions.
- Authentication.
- Connection management.
- Database backups.
- Database restoration.
- Point-in-time recovery.
- Monitoring.
- Configuration.
- Replication.

---

## 9. Python and PostgreSQL Integration

Python will communicate with PostgreSQL using Psycopg 3.

Example:

```python
import psycopg

connection = psycopg.connect(
    host="localhost",
    port=5432,
    dbname="banking_db",
    user="banking_admin",
    password="your_password"
)

with connection.cursor() as cursor:
    cursor.execute(
        "SELECT current_database()"
    )

    print(cursor.fetchone())

connection.close()
```

### Application Design

Python will be responsible for:

- Business logic.
- Input validation.
- Database connection management.
- SQL execution.
- Transaction orchestration.
- Exception handling.
- Logging.

PostgreSQL will be responsible for:

- Persistence.
- Constraints.
- Transactions.
- Locking.
- Referential integrity.
- Query execution.

Parameterized SQL will be used to avoid SQL injection.

---

## 10. Testing Strategy

Testing will focus on both normal operations and failure scenarios.

### Functional Testing

- Customer creation.
- Account creation.
- Deposits.
- Withdrawals.
- Transfers.
- Transaction history.

### Integrity Testing

- Duplicate account numbers.
- Invalid customer references.
- Negative transaction amounts.
- Invalid account states.
- Unbalanced ledger entries.
- Invalid account balances.

### Transaction Testing

- Successful transfer.
- Insufficient balance.
- Invalid destination.
- Failed database operation.
- Transaction rollback.

### Concurrency Testing

Simulate multiple simultaneous requests.

Example scenario:

An account has NPR 10,000.

Two withdrawal requests arrive simultaneously:

- Request A: NPR 8,000.
- Request B: NPR 7,000.

The database must ensure that both requests cannot successfully withdraw funds exceeding the available balance.

### Performance Testing

Generate synthetic datasets containing millions of records.

Measure:

- Query execution time.
- Index performance.
- Sequential vs index scans.
- Join performance.
- Aggregation performance.
- Database behavior as data volume increases.

---

## 11. Development Roadmap

The project will be developed incrementally.

| Phase | Focus | Status |
|---|---|---|
| 1 | Development environment and Docker setup | In progress |
| 2 | Database schema and relational design | In progress |
| 3 | Sample data and basic CRUD operations | Planned |
| 4 | Deposit and withdrawal operations | Planned |
| 5 | Atomic transfers and ACID transactions | Planned |
| 6 | Ledger and idempotency | Planned |
| 7 | Concurrency and locking | Planned |
| 8 | Indexing and query optimization | Planned |
| 9 | Database internals and administration | Planned |
| 10 | Backup, recovery and monitoring | Planned |
| 11 | Large-scale benchmarking | Planned |

---

## 12. Engineering Principles

The following principles guide the implementation:

1. **Data integrity first:** Critical business rules must be enforced at the database level wherever possible.
2. **Atomic operations:** Financial operations must be executed within appropriate database transactions.
3. **Parameterized queries:** Never construct SQL by directly interpolating untrusted values.
4. **Separation of concerns:** Keep application logic, database access, and schema definitions organized.
5. **Idempotency:** Design operations to handle retries safely.
6. **Test failure scenarios:** A database operation is not reliable merely because its successful execution works.
7. **Measure performance:** Use query plans and benchmarks rather than assumptions.
8. **Understand internals:** Learn why PostgreSQL behaves the way it does.

---

## 13. Expected Learning Outcomes

By completing this project, the objective is to develop practical proficiency in:

- Relational database architecture.
- PostgreSQL schema design.
- Advanced SQL.
- Transaction management.
- ACID properties.
- MVCC and concurrency.
- Database locking.
- Indexing and optimization.
- Query execution plans.
- Python database integration.
- Database testing.
- Backup and recovery.
- Production-oriented database engineering.

The project is intended to provide a foundation for working with PostgreSQL in data engineering, backend engineering, and database-oriented software systems.

---

## 14. Future Improvements

Potential extensions include:

- REST API using FastAPI.
- Authentication and role-based authorization.
- Transaction monitoring dashboard.
- Database replication.
- Read replicas.
- Partitioned transaction tables.
- Change Data Capture (CDC).
- Integration with Apache Kafka.
- Airflow-based transaction analytics pipeline.
- PostgreSQL performance monitoring dashboard.

These extensions are optional and will be considered after the core database engineering objectives are completed.

---

## 15. Author

**Manish Adhikari**

Electronics, Communication and Information Engineering  
Pulchowk Campus, Institute of Engineering (IOE)

Data Engineering, Database Systems and AI/ML

---

## License

This project is developed for educational and portfolio purposes. A license will be added when the project is ready for public distribution.