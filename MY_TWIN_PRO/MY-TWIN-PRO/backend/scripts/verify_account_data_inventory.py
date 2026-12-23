"""Read-only catalog verifier for the current account lifecycle contract.

Requires SUPABASE_DB_URL or DATABASE_URL. It reads catalog metadata only and
never reads customer rows or changes database state. A PASS validates table,
owner, export-order, primary-key, RLS and privilege metadata; policy expressions
still require explicit human review.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.account_data_inventory import (
    ACCOUNT_PROFILE_REQUIRED_COLUMNS,
    ACCOUNT_TABLES,
    DELETION_USER_TABLES,
    EXPORT_TABLES,
)


def _role_applies(roles, role_name):
    normalized = {str(role).lower() for role in (roles or [])}
    return "public" in normalized or role_name.lower() in normalized


def evaluate_access_contract(requested_tables, tables, policies, privileges):
    issues = []
    policy_by_table = {}
    for policy in policies:
        policy_by_table.setdefault(policy["table_name"], []).append(policy)
    privilege_by_table_role = {
        (row["table_name"], row["role_name"]): row for row in privileges
    }
    commands = ("select", "insert", "update", "delete")
    report = {}
    for table_name in requested_tables:
        if table_name not in tables:
            continue
        applicable_policies = policy_by_table.get(table_name, [])
        report[table_name] = {"policies": applicable_policies, "roles": {}}
        for role_name in ("anon", "authenticated"):
            privilege = privilege_by_table_role.get((table_name, role_name), {})
            access = {name: bool(privilege.get(name, False)) for name in commands}
            access["applicable_policy_count"] = sum(
                1 for policy in applicable_policies
                if _role_applies(policy.get("roles"), role_name)
            )
            report[table_name]["roles"][role_name] = access
            if role_name == "anon" and any(access[name] for name in commands):
                issues.append({
                    "table": table_name,
                    "issue": "anonymous_role_has_table_privileges",
                })
            if role_name == "authenticated":
                for command in commands:
                    if not access[command]:
                        continue
                    covered = any(
                        _role_applies(policy.get("roles"), role_name)
                        and str(policy.get("cmd", "")).upper() in {"ALL", command.upper()}
                        for policy in applicable_policies
                    )
                    if not covered:
                        issues.append({
                            "table": table_name,
                            "issue": "authenticated_privilege_without_policy",
                            "privilege": command.upper(),
                        })
    return issues, report


async def inspect_inventory(dsn: str) -> dict:
    import asyncpg

    requested = sorted(set(DELETION_USER_TABLES) | {"profiles", "gift_codes"})
    conn = await asyncpg.connect(dsn=dsn, timeout=10, command_timeout=20)
    try:
        table_rows = await conn.fetch(
            """
            SELECT c.relname AS table_name, c.relrowsecurity AS rls_enabled,
                   c.relforcerowsecurity AS rls_forced
              FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname='public' AND c.relkind IN ('r','p')
               AND c.relname = ANY($1::text[])
            """,
            requested,
        )
        column_rows = await conn.fetch(
            """
            SELECT table_name, column_name
              FROM information_schema.columns
             WHERE table_schema='public' AND table_name = ANY($1::text[])
            """,
            requested,
        )
        pk_rows = await conn.fetch(
            """
            SELECT tc.table_name, kcu.column_name, kcu.ordinal_position
              FROM information_schema.table_constraints tc
              JOIN information_schema.key_column_usage kcu
                ON tc.constraint_schema=kcu.constraint_schema
               AND tc.constraint_name=kcu.constraint_name
               AND tc.table_name=kcu.table_name
             WHERE tc.constraint_type='PRIMARY KEY' AND tc.table_schema='public'
               AND tc.table_name = ANY($1::text[])
             ORDER BY tc.table_name,kcu.ordinal_position
            """,
            requested,
        )
        policy_rows = await conn.fetch(
            """
            SELECT tablename AS table_name, policyname AS policy_name, roles,
                   cmd, qual, with_check
              FROM pg_policies
             WHERE schemaname='public' AND tablename = ANY($1::text[])
             ORDER BY tablename,policyname
            """,
            requested,
        )
        privilege_rows = await conn.fetch(
            """
            SELECT t.table_name, r.rolname AS role_name,
                   has_table_privilege(r.rolname, format('public.%I',t.table_name),'SELECT') AS select,
                   has_table_privilege(r.rolname, format('public.%I',t.table_name),'INSERT') AS insert,
                   has_table_privilege(r.rolname, format('public.%I',t.table_name),'UPDATE') AS update,
                   has_table_privilege(r.rolname, format('public.%I',t.table_name),'DELETE') AS delete
              FROM unnest($1::text[]) t(table_name)
              CROSS JOIN pg_roles r
             WHERE r.rolname IN ('anon','authenticated')
               AND to_regclass(format('public.%I',t.table_name)) IS NOT NULL
            """,
            requested,
        )
    finally:
        await conn.close()

    tables = {row["table_name"]: dict(row) for row in table_rows}
    columns = {}
    for row in column_rows:
        columns.setdefault(row["table_name"], set()).add(row["column_name"])
    primary_keys = {}
    for row in pk_rows:
        primary_keys.setdefault(row["table_name"], []).append(row["column_name"])
    policies = [dict(row) for row in policy_rows]
    privileges = [dict(row) for row in privilege_rows]

    issues = []
    warnings = []
    for name in requested:
        if name not in tables:
            issues.append({"table": name, "issue": "table_missing"})
            continue
        if not tables[name]["rls_enabled"]:
            issues.append({"table": name, "issue": "rls_disabled"})
        elif not tables[name]["rls_forced"]:
            warnings.append({"table": name, "issue": "rls_not_forced"})
        if not primary_keys.get(name):
            issues.append({"table": name, "issue": "primary_key_missing"})

    for name, table in ACCOUNT_TABLES.items():
        if name not in tables:
            continue
        for owner in table.owner_columns:
            if owner not in columns.get(name, set()):
                issues.append({"table": name, "issue": "owner_column_missing", "column": owner})
        for order_column in table.order_columns:
            if order_column not in columns.get(name, set()):
                issues.append({"table": name, "issue": "export_order_column_missing", "column": order_column})
        if primary_keys.get(name) != list(table.primary_key):
            issues.append({
                "table": name,
                "issue": "primary_key_contract_mismatch",
                "expected": list(table.primary_key),
                "actual": primary_keys.get(name, []),
            })
        if table.order_columns[-len(table.primary_key):] != table.primary_key:
            issues.append({"table": name, "issue": "export_order_missing_primary_key_tiebreaker"})

    for column in ACCOUNT_PROFILE_REQUIRED_COLUMNS:
        if column not in columns.get("profiles", set()):
            issues.append({"table": "profiles", "issue": "profile_column_missing", "column": column})
    if "used_by" not in columns.get("gift_codes", set()):
        issues.append({"table": "gift_codes", "issue": "shared_code_anonymization_column_missing"})

    access_issues, access_report = evaluate_access_contract(
        requested, tables, policies, privileges
    )
    issues.extend(access_issues)
    return {
        "status": "PASS" if not issues else "FAIL",
        "schema": "public",
        "tables_checked": len(requested),
        "account_tables": len(ACCOUNT_TABLES),
        "export_tables": len(EXPORT_TABLES),
        "deletion_tables": len(DELETION_USER_TABLES),
        "issues": issues,
        "warnings": warnings,
        "primary_keys": primary_keys,
        "access_control": access_report,
        "policy_review_required": True,
        "policy_review_note": (
            "Policy presence is not proof of owner isolation. Review every qual/with_check "
            "predicate; this verifier intentionally does not infer semantic correctness."
        ),
    }


def main() -> int:
    dsn = os.getenv("SUPABASE_DB_URL") or os.getenv("DATABASE_URL")
    if not dsn:
        print("SUPABASE_DB_URL or DATABASE_URL is required; no database was contacted.", file=sys.stderr)
        return 2
    try:
        report = asyncio.run(inspect_inventory(dsn))
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error_type": type(exc).__name__}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
