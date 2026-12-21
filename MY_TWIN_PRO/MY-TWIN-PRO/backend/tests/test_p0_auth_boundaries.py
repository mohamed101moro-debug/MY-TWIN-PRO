import ast
from pathlib import Path

from fastapi import HTTPException

from app.api.dependencies.auth import get_pending_deletion_user_id


ROOT = Path(__file__).resolve().parents[2]
AUTH_ROUTE = (ROOT / "backend/app/api/routes/auth.py").read_text()
AUTH_DEP = (ROOT / "backend/app/api/dependencies/auth.py").read_text()


def _function_source(source: str, function_name: str) -> str:
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
            return ast.get_source_segment(source, node) or ""
    raise AssertionError(f"missing function: {function_name}")


def test_signup_does_not_fallback_to_password_login():
    signup = _function_source(AUTH_ROUTE, "signup")
    assert "sign_up" in signup
    assert "sign_in_with_password" not in signup
    assert "requires_email_confirmation" in signup
    assert "response.status_code = 202" in signup


def test_restore_dependency_is_separate_and_checks_live_pending_state():
    assert "get_pending_deletion_user_id" in AUTH_DEP
    dependency = _function_source(AUTH_DEP, "get_pending_deletion_user_id")
    assert 'row.get("status") != "pending_deletion"' in dependency
    assert 'row.get("deletion_started_at") is not None' in dependency
    assert "get_user(token)" in dependency


def test_pending_deletion_status_route_is_restore_scoped():
    source = (ROOT / "backend/app/api/routes/auth.py").read_text()
    assert 'router.get("/pending-deletion")' in source
    route = _function_source(source, "pending_deletion_status")
    assert "get_pending_deletion_user_id" in route
    assert '"restore_possible": True' in route


def test_normal_dependency_rejects_pending_or_leased_accounts():
    active_check = _function_source(AUTH_DEP, "_require_active_profile")
    assert 'row.get("status") != "active"' in active_check
    assert 'row.get("deletion_started_at")' in active_check
