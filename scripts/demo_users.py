"""The fictional Northstar demo logins, and what each one should be able to see.

Shared by seed_users.py (creates them) and check_rls.py (proves the rules).
Property and document names match supabase/seed.sql.
"""

MAPLE = "11111111-1111-1111-1111-111111111111"
RIVERSIDE = "22222222-2222-2222-2222-222222222222"

COMPANY_STAFF_DOCS = {
    "Tenant handbook",
    "Rent and late fee policy",  # v1 (retired) and v2 (current) share a title
}

DEMO_USERS = [
    {
        "email": "admin@example.com",
        "full_name": "Avery Admin",
        "role": "admin",
        "properties": [],
        "expect_properties": {
            "Maple Court Apartments",
            "Riverside Townhomes",
            "Cedar Ridge Duplexes",
        },
        "expect_documents": COMPANY_STAFF_DOCS
        | {
            "Vendor rates and contracts",
            "Maple Court pet rules",
            "Riverside parking rules",
            "Riverside vendor key access",
        },
        "expect_can_add_document": True,
    },
    {
        "email": "manager.maple@example.com",
        "full_name": "Morgan Manager",
        "role": "manager",
        "properties": [MAPLE],
        "expect_properties": {"Maple Court Apartments"},
        "expect_documents": COMPANY_STAFF_DOCS
        | {"Vendor rates and contracts", "Maple Court pet rules"},
        "expect_can_add_document": True,
    },
    {
        "email": "staff.maple@example.com",
        "full_name": "Sam Staff",
        "role": "staff",
        "properties": [MAPLE],
        "expect_properties": {"Maple Court Apartments"},
        "expect_documents": COMPANY_STAFF_DOCS | {"Maple Court pet rules"},
        "expect_can_add_document": False,
    },
    {
        "email": "staff.riverside@example.com",
        "full_name": "Riley Staff",
        "role": "staff",
        "properties": [RIVERSIDE],
        "expect_properties": {"Riverside Townhomes"},
        "expect_documents": COMPANY_STAFF_DOCS | {"Riverside parking rules"},
        "expect_can_add_document": False,
    },
]
