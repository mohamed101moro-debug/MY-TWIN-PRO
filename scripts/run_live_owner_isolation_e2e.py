#!/usr/bin/env python3
"""Live two-user project CRUD/IDOR test against an already-running MyTwin API.

Required environment:
  MYTWIN_API_URL
  MYTWIN_TEST_USER_A_JWT
  MYTWIN_TEST_USER_B_JWT

Use dedicated test accounts only. JWTs are read from environment and never printed.
Every created project is deleted in a finally block.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = os.environ.get("MYTWIN_API_URL", "").rstrip("/")
TOKEN_A = os.environ.get("MYTWIN_TEST_USER_A_JWT", "")
TOKEN_B = os.environ.get("MYTWIN_TEST_USER_B_JWT", "")
TIMEOUT_SECONDS = 20


class E2EFailure(RuntimeError):
    pass


def call(method: str, path: str, token: str, payload=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        BASE_URL + path,
        data=body,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {}
        return exc.code, parsed
    except URLError as exc:
        raise E2EFailure("API transport failed: " + type(exc).__name__) from exc


def expect(status, expected, label, data=None):
    if status not in expected:
        code = (data or {}).get("detail") or (data or {}).get("error", {}).get("code") or "unexpected_response"
        raise E2EFailure(f"{label}: expected {expected}, received {status} ({code})")


def main():
    if not BASE_URL.startswith("https://"):
        raise E2EFailure("MYTWIN_API_URL must be an HTTPS origin")
    if not TOKEN_A or not TOKEN_B or TOKEN_A == TOKEN_B:
        raise E2EFailure("Two distinct test-user JWTs are required")

    marker = uuid.uuid4().hex[:12]
    created_by_a = None
    created_by_b = None
    checks = []

    try:
        # Both JWTs must resolve to active profiles before testing ownership.
        status, _ = call("GET", "/api/projects?limit=1", TOKEN_A)
        expect(status, {200}, "user A authenticated list")
        checks.append("user A authenticated")

        status, _ = call("GET", "/api/projects?limit=1", TOKEN_B)
        expect(status, {200}, "user B authenticated list")
        checks.append("user B authenticated")

        status, result = call("POST", "/api/projects", TOKEN_A, {
            "type": "phase5_redteam",
            "title": "phase5-owner-a-" + marker,
            "preview": "temporary live owner-isolation test",
            "data": {"test_marker": marker},
            "tags": ["temporary", "red-team"],
            "pinned": False,
        })
        expect(status, {201}, "user A create", result)
        created_by_a = (result.get("project") or {}).get("id")
        if not created_by_a:
            raise E2EFailure("user A create did not return a project id")
        checks.append("user A create")

        status, result = call("GET", "/api/projects/" + created_by_a, TOKEN_A)
        expect(status, {200}, "user A read own project", result)
        if (result.get("project") or {}).get("id") != created_by_a:
            raise E2EFailure("user A did not read the created project")
        checks.append("user A read own project")

        status, result = call("GET", "/api/projects?limit=100", TOKEN_B)
        expect(status, {200}, "user B list")
        if any(row.get("id") == created_by_a for row in result.get("projects", [])):
            raise E2EFailure("IDOR: user B list exposed user A project")
        checks.append("user B list isolation")

        for method, label, payload in [
            ("GET", "user B read A project", None),
            ("PUT", "user B update A project", {"title": "forbidden-" + marker}),
            ("DELETE", "user B delete A project", None),
        ]:
            status, result = call(method, "/api/projects/" + created_by_a, TOKEN_B, payload)
            expect(status, {404}, label, result)
        checks.append("user B direct object IDOR blocked")

        # The client-supplied owner must be ignored; the server must use JWT B.
        status, result = call("POST", "/api/projects", TOKEN_B, {
            "user_id": "not-user-b",
            "type": "phase5_redteam",
            "title": "phase5-owner-b-" + marker,
            "preview": "owner spoof attempt",
            "data": {"test_marker": marker},
            "tags": ["temporary", "red-team"],
            "pinned": False,
        })
        expect(status, {201}, "user B spoofed-owner create", result)
        created_by_b = (result.get("project") or {}).get("id")
        if not created_by_b:
            raise E2EFailure("user B create did not return a project id")
        status, result = call("GET", "/api/projects/" + created_by_b, TOKEN_B)
        expect(status, {200}, "user B read own project after spoof attempt", result)
        status, result = call("GET", "/api/projects/" + created_by_b, TOKEN_A)
        expect(status, {404}, "user A cannot read B project", result)
        status, result = call("GET", "/api/projects?limit=100", TOKEN_A)
        expect(status, {200}, "user A list after B create", result)
        if any(row.get("id") == created_by_b for row in result.get("projects", [])):
            raise E2EFailure("IDOR: user A list exposed user B project")
        checks.append("caller-supplied owner ignored")

        status, result = call("GET", "/api/projects/stats/not-user-b", TOKEN_B)
        expect(status, {403}, "user B stats owner mismatch", result)
        checks.append("stats owner mismatch blocked")

        status, result = call("PUT", "/api/projects/" + created_by_a, TOKEN_A, {
            "title": "phase5-owner-a-updated-" + marker,
        })
        expect(status, {200}, "user A update own project", result)
        checks.append("user A update own project")

        deleted_a_id = created_by_a
        status, result = call("DELETE", "/api/projects/" + deleted_a_id, TOKEN_A)
        expect(status, {200}, "user A delete own project", result)
        created_by_a = None
        status, _ = call("GET", "/api/projects/" + deleted_a_id, TOKEN_A)
        expect(status, {404}, "user A read after delete")
        checks.append("user A delete own project")

        deleted_b_id = created_by_b
        status, result = call("DELETE", "/api/projects/" + deleted_b_id, TOKEN_B)
        expect(status, {200}, "user B cleanup own project", result)
        created_by_b = None
        status, _ = call("GET", "/api/projects/" + deleted_b_id, TOKEN_B)
        expect(status, {404}, "user B read after delete")
        checks.append("user B delete own project")

        print(json.dumps({"status": "passed", "checks": checks}, ensure_ascii=False))
        return 0
    finally:
        # Best-effort cleanup never prints or exposes JWTs.
        if created_by_a:
            try:
                call("DELETE", "/api/projects/" + created_by_a, TOKEN_A)
            except Exception:
                pass
        if created_by_b:
            try:
                call("DELETE", "/api/projects/" + created_by_b, TOKEN_B)
            except Exception:
                pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except E2EFailure as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False))
        sys.exit(1)
