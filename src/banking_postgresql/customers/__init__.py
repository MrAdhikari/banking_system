"""Public exports for customer management operations.

Callers use this package to access customer create, retrieve, update, list,
and delete functions without depending on the internal service module.
"""

from .service import (
    create_customer,
    delete_customer,
    get_customer,
    get_customer_by_email,
    list_customers,
    update_customer,
)

__all__ = [
    "create_customer",
    "delete_customer",
    "get_customer",
    "get_customer_by_email",
    "list_customers",
    "update_customer",
]
