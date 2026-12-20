"""The role/permission matrix."""

from __future__ import annotations

import pytest

from app.core.permissions import ROLE_PERMISSIONS, Permission, Role, has_permission

OWNER_ONLY = {
    Permission.USERS_MANAGE,
    Permission.TARIFF_MANAGE,
    Permission.AUDIT_VIEW,
    Permission.DAY_REOPEN,
    Permission.PRIVACY_ADMIN,
}


def test_owner_has_every_permission() -> None:
    assert ROLE_PERMISSIONS[Role.OWNER] == frozenset(Permission)


def test_roles_are_strictly_nested() -> None:
    assert ROLE_PERMISSIONS[Role.CASHIER] < ROLE_PERMISSIONS[Role.MANAGER]
    assert ROLE_PERMISSIONS[Role.MANAGER] < ROLE_PERMISSIONS[Role.OWNER]


@pytest.mark.parametrize("permission", sorted(OWNER_ONLY))
@pytest.mark.parametrize("role", [Role.MANAGER, Role.CASHIER])
def test_owner_only_permissions_are_denied_to_others(role: Role, permission: Permission) -> None:
    assert not has_permission(role, permission)


@pytest.mark.parametrize(
    "permission",
    [
        Permission.TARIFF_MANAGE,
        Permission.DAY_REOPEN,
        Permission.DISCOUNT_ANY,
        Permission.EXPENSES_MANAGE,
        Permission.REPORTS_VIEW,
        Permission.DASHBOARD_VIEW,
        Permission.CUSTOMERS_VIEW_PHONE,
        Permission.DAY_CLOSE,
        Permission.TABLES_MANAGE,
    ],
)
def test_cashier_is_denied_management_permissions(permission: Permission) -> None:
    assert not has_permission(Role.CASHIER, permission)


@pytest.mark.parametrize(
    "permission",
    [
        Permission.SESSIONS_OPERATE,
        Permission.CUSTOMERS_READ,
        Permission.CUSTOMERS_WRITE,
        Permission.PAYMENTS_RECORD,
        Permission.DUES_COLLECT,
        Permission.DISCOUNT_LIMITED,
        Permission.TABLES_VIEW,
        Permission.BILLING_VIEW,
    ],
)
def test_cashier_can_run_the_counter(permission: Permission) -> None:
    assert has_permission(Role.CASHIER, permission)


def test_manager_runs_operations_but_not_administration() -> None:
    manager = ROLE_PERMISSIONS[Role.MANAGER]
    assert Permission.DISCOUNT_ANY in manager
    assert Permission.DAY_CLOSE in manager
    assert not manager & OWNER_ONLY


def test_every_role_has_an_entry() -> None:
    assert set(ROLE_PERMISSIONS) == set(Role)
