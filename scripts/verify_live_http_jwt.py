#!/usr/bin/env python3
"""Read-only production HTTP/JWT smoke and tenant-isolation checks.

Requires two dedicated, non-personal E2E users and one project owned by user A.
Never creates, updates, or deletes production data. Tokens are never printed.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = os.environ.get("MYTWIN_E2E_API_URL", "").rstrip("/")
TOKEN_A = os.environ.get("MYTWIN_E2E_USER_A_JWT", "")
TOKEN_B = os.environ.get("MYTWIN_E2E_USER_B_JWT", "")
PROJECT_A = os.environ.get("MYTWIN_E2E_USER_A_PROJECT_ID", "")

if not BASE_URL.startswith("https://"):
    raise SystemExit("MYTWIN_E2E_API_URL must be an HTTPS URL.")
missing = [
    name for name, value in (
        ("MYTWIN_E2E_USER_A_JWT", TOKEN_A),
        ("MYTWIN_E2E_USER_B_JWT", TOKEN_B),
        ("MYTWIN_E2E_USER_A_PROJECT_ID", PROJECT_A),
    ) if not value
]
if missing:
    raise SystemExit("Missing required GitHub Actions secrets: " + ", ".join(missing))


def request(path: str, token: str | None = None) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE_URL + path, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            raw = response.read(1_000_000)
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read(16_384)
        status = exc.code
    except Exception as exc:
        raise AssertionError(f"HTTP transport failed for {path}: {type(exc).__name__}") from None
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else None
    except Exception:
        payload = None
    return status, payload


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("PASS " + message)


def project_ids(payload: Any) -> set[str]:
    rows = payload
    if isinstance(payload, dict):
        rows = payload.get("projects", payload.get("items", []))
    if not isinstance(rows, list):
        return set()
    return {
        str(row.get("id"))
        for row in rows
        if isinstance(row, dict) and row.get("id") is not None
    }


def main() -> None:
    # Authentication must fail closed before any tenant data is returned.
    status, _ = request("/api/projects")
    check(status in (401, 403), f"anonymous request rejected ({status})")

    status, _ = request("/api/projects", "invalid.jwt.token")
    check(status in (401, 403), f"invalid bearer token rejected ({status})")

    # Core protected read contracts must work with both dedicated test users.
    protected_reads = (
        "/api/projects",
        "/api/memories/",
        "/api/twin/state",
        "/api/relationship/state",
        "/api/relationship/health",
        "/api/goals",
        "/api/files?limit=1&offset=0",
        "/api/system/status",
        "/api/billing/status",
    )
    for path in protected_reads:
        for label, token in (("user A", TOKEN_A), ("user B", TOKEN_B)):
            status, _ = request(path, token)
            check(status == 200, f"{label} authorized GET {path} ({status})")

    # Confirm the fixture is actually in user A's tenant listing before testing IDOR.
    status_a_list, projects_a = request("/api/projects", TOKEN_A)
    check(status_a_list == 200, f"user A project listing is available ({status_a_list})")
    check(PROJECT_A in project_ids(projects_a), "user A listing includes its E2E fixture")

    # A known fixture row must be visible to its owner and invisible to user B.
    encoded_id = urllib.parse.quote(PROJECT_A, safe="")
    status_a, _ = request(f"/api/projects/{encoded_id}", TOKEN_A)
    check(status_a == 200, f"user A can read own E2E project ({status_a})")

    status_b, _ = request(f"/api/projects/{encoded_id}", TOKEN_B)
    check(status_b in (403, 404), f"user B cannot read user A project ({status_b})")

    status, projects_b = request("/api/projects", TOKEN_B)
    check(status == 200, "user B project listing is available")
    check(PROJECT_A not in project_ids(projects_b), "user B listing excludes user A project")

    print("PASS read-only live HTTP/JWT smoke suite completed")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        print("FAIL " + str(exc), file=sys.stderr)
        raise SystemExit(1)
