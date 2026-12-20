# Backend test strategy

## Unit and contract tests

Run with:

```bash
pytest -q backend/tests
```

The suite must not require production credentials or contact production services. Feature tests inject deterministic AI and memory dependencies. API contract tests exercise public health endpoints and assert authentication boundaries for protected routes. TCMA tests use fake database adapters for user/engine isolation. Private file storage tests use a fake storage/database adapter to verify owner-scoped listing, signed downloads, and deletion, including cross-account denial without touching another user's object.

## Isolated Supabase integration tests

Tests marked `integration` run only when both variables point to a dedicated, disposable test project:

- `MYTWIN_TEST_SUPABASE_URL`
- `MYTWIN_TEST_SUPABASE_SERVICE_KEY`

The test fixture maps these values into the Supabase client only for marked tests. Never set them to production credentials. Without both variables, integration tests are reported as skipped with an explicit reason.

GitHub Actions accepts the same values from repository secrets with those exact names. No production secret is required by normal CI.

## Legacy contract migration

The historical API and memory tests have been rewritten against the current FastAPI and TCMA interfaces and are included in normal pytest collection. The removed `backend.memory_engine` import and obsolete route assumptions are not retained.

## Live authenticated HTTP CRUD against the existing project

The opt-in test `test_live_authenticated_project_http.py` targets the current Railway API and its existing Supabase project. It does **not** require a separate database. It uses two already-provisioned, dedicated test accounts with real Supabase access tokens and creates/deletes one uniquely named project row through the public HTTP API.

Configure these repository secrets to enable it in GitHub Actions:

- `MYTWIN_LIVE_API_BASE_URL` — the deployed Railway API base URL.
- `MYTWIN_LIVE_OWNER_A_JWT` — a valid access token for dedicated test user A.
- `MYTWIN_LIVE_OWNER_B_JWT` — a valid access token for dedicated test user B.

The test verifies owner create/read/update/delete, list visibility, and cross-user GET/PUT/DELETE denial. It uses no service-role key and does not change user credentials. The test removes its unique project row in a `finally` block. Do not use ordinary customer accounts; use dedicated test identities.

Run locally with:

```bash
pytest -q -m live_integration backend/tests/test_live_authenticated_project_http.py
```

If the three variables are absent, the live test is explicitly skipped; a skipped test is not evidence of live HTTP/JWT verification.
