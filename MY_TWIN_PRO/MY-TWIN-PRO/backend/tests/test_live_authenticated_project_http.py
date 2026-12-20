"""Opt-in live HTTP CRUD/IDOR test against the existing Railway + Supabase deployment.

Use two dedicated, already-authenticated test users. The test creates one uniquely
named project through the real HTTP API, exercises owner and non-owner operations,
and deletes the row in a finally block. No separate database is required.
"""
import os
import uuid

import httpx
import pytest


@pytest.mark.live_integration
@pytest.mark.asyncio
async def test_live_jwt_project_crud_and_owner_isolation():
    api_url = os.getenv("MYTWIN_LIVE_API_BASE_URL", "").rstrip("/")
    owner_token = os.getenv("MYTWIN_LIVE_OWNER_A_JWT", "")
    foreign_token = os.getenv("MYTWIN_LIVE_OWNER_B_JWT", "")
    if not (api_url and owner_token and foreign_token):
        pytest.skip(
            "requires MYTWIN_LIVE_API_BASE_URL, MYTWIN_LIVE_OWNER_A_JWT, "
            "and MYTWIN_LIVE_OWNER_B_JWT for two dedicated test users"
        )

    run_id = uuid.uuid4().hex
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    foreign_headers = {"Authorization": f"Bearer {foreign_token}"}
    project_id = None

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            created = await client.post(
                f"{api_url}/api/projects",
                headers=owner_headers,
                json={
                    "type": "live_integration_test",
                    "title": f"live-crud-{run_id}",
                    "preview": "Disposable live HTTP ownership test",
                    "data": {"run_id": run_id},
                    "tags": ["automated", "temporary"],
                    "pinned": False,
                },
            )
            assert created.status_code == 201, created.text
            project_id = created.json()["project"]["id"]

            owner_read = await client.get(
                f"{api_url}/api/projects/{project_id}", headers=owner_headers
            )
            assert owner_read.status_code == 200
            assert owner_read.json()["project"]["data"]["run_id"] == run_id

            assert (await client.get(
                f"{api_url}/api/projects/{project_id}", headers=foreign_headers
            )).status_code == 404
            assert (await client.put(
                f"{api_url}/api/projects/{project_id}",
                headers=foreign_headers,
                json={"title": "IDOR attempt"},
            )).status_code == 404
            assert (await client.delete(
                f"{api_url}/api/projects/{project_id}", headers=foreign_headers
            )).status_code == 404

            owner_list = await client.get(f"{api_url}/api/projects", headers=owner_headers)
            foreign_list = await client.get(f"{api_url}/api/projects", headers=foreign_headers)
            assert any(row["id"] == project_id for row in owner_list.json()["projects"])
            assert all(row["id"] != project_id for row in foreign_list.json()["projects"])

            updated = await client.put(
                f"{api_url}/api/projects/{project_id}",
                headers=owner_headers,
                json={"title": f"live-crud-{run_id}-updated", "pinned": True},
            )
            assert updated.status_code == 200
            assert updated.json()["project"]["pinned"] is True

            deleted = await client.delete(
                f"{api_url}/api/projects/{project_id}", headers=owner_headers
            )
            assert deleted.status_code == 200
            project_id = None
        finally:
            if project_id:
                # Cleanup is owner-authenticated and limited to this unique test row.
                await client.delete(
                    f"{api_url}/api/projects/{project_id}", headers=owner_headers
                )
