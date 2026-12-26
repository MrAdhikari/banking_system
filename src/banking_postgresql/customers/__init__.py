"""Customer management operations."""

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
