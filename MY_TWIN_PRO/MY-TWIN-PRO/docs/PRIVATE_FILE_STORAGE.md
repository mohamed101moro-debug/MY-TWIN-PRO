# MyTwin private file storage

## Contract

- Private Supabase Storage bucket: `mytwin-private-files`.
- Postgres stores metadata and SHA-256 only; file bytes remain in Storage.
- Backend routes authenticate with the existing Supabase JWT dependency and scope every query by the authenticated user ID.
- Object paths are generated server-side as `<auth-user-id>/<uuid>.<extension>`; client filenames never become object paths.
- Maximum file size is 20 MiB. Only explicitly allowlisted image, PDF, UTF-8 text/JSON/CSV/Markdown and Office Open XML types are accepted. The server checks signatures or text decoding instead of trusting the multipart MIME header.
- Buckets are private. The service-role key remains server-side. Download links are signed for five minutes.
- Metadata insertion failure triggers a best-effort Storage rollback. The API does not automatically persist raw camera, microphone, screen or other sensor captures.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| POST | `/api/files` | Upload one multipart field named `file` |
| GET | `/api/files` | List the caller's files (limit/offset) |
| GET | `/api/files/{file_id}/download` | Issue a five-minute signed URL for an owned file |
| DELETE | `/api/files/{file_id}` | Delete an owned object and its metadata |

## Rollout order

1. Confirm the target Supabase project is the MyTwin project, not a shared/other product database.
2. Back up the target database and review its migration history.
3. Apply `20261219000600_private_user_file_storage.sql` to a non-production environment first.
4. Run the backend contract tests and integration tests for owner isolation, upload, signed download, and deletion.
5. Deploy the backend only after the target bucket and table are verified.

Do not apply this migration to a Supabase project whose identity has not been confirmed. The connected Supabase project discovered during this work currently exposes a Qaddaha/game schema and must not be assumed to be MyTwin's database.
