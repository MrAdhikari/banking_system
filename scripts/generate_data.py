"""Generate realistic synthetic banking data for local testing and benchmarks.

This script seeds missing reference data, creates uniquely named customers and
accounts, and performs random deposits, withdrawals, and transfers.  Command-line
counts and a reproducible random seed control the generated dataset.  Existing
duplicate resources are safely skipped; insufficient-funds operations are omitted.

Usage:
    uv run python scripts/generate_data.py --branches 5 --customers 50 --accounts 100 --operations 200
"""

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from banking_postgresql.accounts import (
    create_account,
    create_account_type,
    create_branch,
    list_account_types,
    list_branches,
)
from banking_postgresql.customers import create_customer
from banking_postgresql.database import transaction
from banking_postgresql.exceptions import (
    DuplicateResourceError,
    InsufficientFundsError,
)
from banking_postgresql.transactions import deposit, transfer, withdraw

DEFAULT_BRANCHES: tuple[tuple[str, str, str], ...] = (
    ("Kathmandu Main Branch", "KTM-001", "Durbar Marg, Kathmandu"),
    ("Lalitpur Patan Branch", "LTP-001", "Pulchowk, Lalitpur"),
    ("Pokhara Lakeside Branch", "PKR-001", "Lakeside, Pokhara"),
    ("Biratnagar Central Branch", "BRT-001", "Main Road, Biratnagar"),
    ("Chitwan Bharatpur Branch", "CHT-001", "Narayangadh, Chitwan"),
)

DEFAULT_ACCOUNT_TYPES: tuple[tuple[str, Decimal], ...] = (
    ("savings", Decimal("500.00")),
    ("current", Decimal("0.00")),
    ("fixed_deposit", Decimal("5000.00")),
)

FIRST_NAMES = (
    "Aarav",
    "Ananya",
    "Bibek",
    "Dipika",
    "Kiran",
    "Manish",
    "Nisha",
    "Prakash",
    "Ramesh",
    "Sita",
    "Sujan",
    "Sunita",
)

LAST_NAMES = (
    "Adhikari",
    "Bhattarai",
    "Gurung",
    "Karki",
    "Magar",
    "Poudel",
    "Rai",
    "Shrestha",
    "Tamang",
    "Thapa",
)


def seed_reference_data(num_branches: int) -> tuple[list[int], list[int]]:
    """Ensure baseline branches and account types exist and return their IDs."""
    with transaction() as conn:
        existing_types = list_account_types(conn)
        if not existing_types:
            for type_name, min_bal in DEFAULT_ACCOUNT_TYPES:
                create_account_type(conn, type_name, min_bal)
            existing_types = list_account_types(conn)

        existing_branches = list_branches(conn)
        if len(existing_branches) < num_branches:
            for idx in range(num_branches):
                if idx < len(DEFAULT_BRANCHES):
                    name, code, address = DEFAULT_BRANCHES[idx]
                else:
                    code = f"BR-{idx + 1:03d}"
                    name = f"Regional Branch {idx + 1}"
                    address = f"Ward {idx + 1}, Nepal"
                try:
                    create_branch(conn, name, code, address)
                except DuplicateResourceError:
                    pass
            existing_branches = list_branches(conn)

    return (
        [b["branch_id"] for b in existing_branches],
        [t["account_type_id"] for t in existing_types],
    )


def generate_data(
    *,
    num_branches: int = 5,
    num_customers: int = 50,
    num_accounts: int = 80,
    num_operations: int = 200,
    seed: int = 42,
) -> None:
    """Populate branches, account types, customers, accounts, and transactions."""
    rng = random.Random(seed)
    branch_ids, account_type_ids = seed_reference_data(num_branches)

    customer_ids: list[int] = []
    run_tag = uuid4().hex[:6]

    with transaction() as conn:
        for i in range(num_customers):
            full_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            email = f"customer.{run_tag}.{i + 1}@example.com"
            phone = f"+977-98{rng.randint(10_000_000, 99_999_999)}"
            dob = date(1975, 1, 1) + timedelta(days=rng.randint(0, 10_000))
            try:
                customer = create_customer(
                    conn,
                    full_name,
                    email,
                    phone=phone,
                    address=f"Street {rng.randint(1, 50)}, Kathmandu",
                    date_of_birth=dob,
                )
                customer_ids.append(customer["customer_id"])
            except DuplicateResourceError:
                continue

        account_ids: list[int] = []
        for i in range(num_accounts):
            account_number = f"NP-{run_tag.upper()}-{i + 1:06d}"
            opening = Decimal(rng.randint(2_000, 100_000)).quantize(Decimal("0.01"))
            account = create_account(
                conn,
                account_number,
                rng.choice(customer_ids),
                rng.choice(branch_ids),
                rng.choice(account_type_ids),
                initial_balance=opening,
            )
            account_ids.append(account["account_id"])

        completed = 0
        for _ in range(num_operations):
            op = rng.choices(
                ("deposit", "withdrawal", "transfer"),
                weights=(0.35, 0.25, 0.40),
                k=1,
            )[0]
            amount = Decimal(rng.randint(100, 5_000)).quantize(Decimal("0.01"))
            try:
                if op == "deposit":
                    deposit(conn, rng.choice(account_ids), amount, description="Seed deposit")
                elif op == "withdrawal":
                    withdraw(conn, rng.choice(account_ids), amount, description="Seed withdrawal")
                else:
                    src, dst = rng.sample(account_ids, 2)
                    transfer(conn, src, dst, amount, description="Seed transfer")
                completed += 1
            except InsufficientFundsError:
                continue

    print(
        f"Seeded {len(customer_ids)} customers, {len(account_ids)} accounts, "
        f"and {completed} financial operations (tag={run_tag})."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate synthetic banking data.")
    parser.add_argument("--branches", type=int, default=5)
    parser.add_argument("--customers", type=int, default=50)
    parser.add_argument("--accounts", type=int, default=80)
    parser.add_argument("--operations", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    generate_data(
        num_branches=args.branches,
        num_customers=args.customers,
        num_accounts=args.accounts,
        num_operations=args.operations,
        seed=args.seed,
    )
