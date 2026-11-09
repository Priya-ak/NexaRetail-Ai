"""Role -> permission mapping. Enforced server-side by deps.require()."""
OWNER = "owner"; MANAGER = "branch_manager"; CASHIER = "cashier"
INVENTORY = "inventory_manager"; ACCOUNTANT = "accountant"; EMPLOYEE = "employee"
ROLES = [OWNER, MANAGER, CASHIER, INVENTORY, ACCOUNTANT, EMPLOYEE]

ALL = {
    "business:write", "settings:write", "branches:read", "branches:write",
    "employees:read", "employees:write", "products:read", "products:write",
    "customers:read", "customers:write", "suppliers:read", "suppliers:write",
    "inventory:read", "inventory:adjust", "sales:read", "sales:read_all", "sales:create", "sales:discount_any",
    "returns:process", "purchases:read", "purchases:write", "purchases:approve", "purchases:receive",
    "transfers:read", "transfers:write", "transfers:approve", "expenses:read", "expenses:write",
    "payments:read", "payments:write", "reports:read", "analytics:read", "audit:read", "notifications:read",
    "reports:inventory", "reports:finance",
}

ROLE_PERMS: dict[str, set[str]] = {
    OWNER: set(ALL),
    MANAGER: {
        "branches:read", "employees:read", "products:read", "customers:read", "customers:write",
        "suppliers:read", "inventory:read", "inventory:adjust", "sales:read", "sales:read_all", "sales:create",
        "sales:discount_any", "returns:process", "purchases:read", "purchases:write", "purchases:receive",
        "purchases:approve", "transfers:read", "transfers:write", "transfers:approve", "expenses:read", "expenses:write",
        "payments:read", "reports:read", "reports:inventory", "analytics:read", "notifications:read",
    },
    CASHIER: {"products:read", "customers:read", "customers:write", "inventory:read", "sales:read", "sales:create", "notifications:read"},
    INVENTORY: {
        "branches:read", "products:read", "products:write", "suppliers:read", "suppliers:write",
        "inventory:read", "inventory:adjust", "purchases:read", "purchases:write", "purchases:receive",
        "transfers:read", "transfers:write", "reports:read", "reports:inventory", "analytics:read", "notifications:read",
    },
    ACCOUNTANT: {
        "branches:read", "sales:read", "sales:read_all", "purchases:read", "payments:read", "payments:write",
        "expenses:read", "expenses:write", "reports:read", "reports:finance", "analytics:read",
        "suppliers:read", "customers:read", "products:read", "notifications:read",
    },
    EMPLOYEE: {"products:read", "inventory:read", "notifications:read"},
}
