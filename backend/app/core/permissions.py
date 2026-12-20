"""Roles and the permission matrix. Enforced on the server for every endpoint."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    CASHIER = "cashier"


class Permission(StrEnum):
    # Administration
    USERS_MANAGE = "users.manage"
    TARIFF_MANAGE = "tariff.manage"
    AUDIT_VIEW = "audit.view"
    DAY_REOPEN = "day.reopen"
    PRIVACY_ADMIN = "privacy.admin"  # customer data export / anonymise
    # Operations
    TABLES_MANAGE = "tables.manage"
    TABLES_VIEW = "tables.view"
    CUSTOMERS_READ = "customers.read"
    CUSTOMERS_WRITE = "customers.write"
    CUSTOMERS_VIEW_PHONE = "customers.view_phone"
    SESSIONS_OPERATE = "sessions.operate"
    # Money
    BILLING_VIEW = "billing.view"
    DISCOUNT_LIMITED = "billing.discount_limited"
    DISCOUNT_ANY = "billing.discount_any"
    PAYMENTS_RECORD = "payments.record"
    DUES_COLLECT = "dues.collect"
    EXPENSES_MANAGE = "expenses.manage"
    DAY_CLOSE = "day.close"
    # Insight
    DASHBOARD_VIEW = "dashboard.view"
    REPORTS_VIEW = "reports.view"


_OPERATIONS = {
    Permission.TABLES_VIEW,
    Permission.CUSTOMERS_READ,
    Permission.CUSTOMERS_WRITE,
    Permission.SESSIONS_OPERATE,
    Permission.BILLING_VIEW,
    Permission.PAYMENTS_RECORD,
    Permission.DUES_COLLECT,
}

_MANAGER_EXTRA = {
    Permission.TABLES_MANAGE,
    Permission.CUSTOMERS_VIEW_PHONE,
    Permission.DISCOUNT_LIMITED,
    Permission.DISCOUNT_ANY,
    Permission.EXPENSES_MANAGE,
    Permission.DAY_CLOSE,
    Permission.DASHBOARD_VIEW,
    Permission.REPORTS_VIEW,
}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.CASHIER: frozenset(_OPERATIONS | {Permission.DISCOUNT_LIMITED}),
    Role.MANAGER: frozenset(_OPERATIONS | _MANAGER_EXTRA),
    Role.OWNER: frozenset(Permission),
}


def has_permission(role: Role, permission: Permission) -> bool:
    """Whether ``role`` is allowed ``permission``."""
    return permission in ROLE_PERMISSIONS[role]
