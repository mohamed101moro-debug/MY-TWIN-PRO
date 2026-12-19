# MyTwin private file storage

## Deployed database contract

- Target Supabase project: `nckgqvpocawknhkruhip` (My Twin, eu-central-1).
- Applied migration version: `20261219021821_private_user_file_storage`.
- Private Storage bucket: `mytwin-private-files` (`public=false`, maximum object size 20 MiB).
- Postgres table: `public.user_files`; metadata and SHA-256 only. File bytes remain in Storage.
- RLS is enabled. The only table policy is owner-scoped SELECT for authenticated users; client write privileges are revoked. Backend operations use the service-role client only after validating the caller's JWT and active profile.
- Object paths are generated server-side as `<auth-user-id>/<uuid>.<extension>`.
- Allowlisted types: JPEG, PNG, WebP, PDF, UTF-8 text/Markdown/CSV/JSON, DOCX, XLSX and PPTX.
- Download URLs are signed for five minutes.
- The migration was applied to the connected MyTwin project on 2026-12-19. A separate staging project was not used for this operation.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| POST | `/api/files` | Upload one multipart field named `file` |
| GET | `/api/files` | List the authenticated user's files (limit/offset) |
| GET | `/api/files/{file_id}/download` | Issue a five-minute signed URL for an owned file |
| DELETE | `/api/files/{file_id}` | Delete an owned object and its metadata |

## Client integration

- `lib/httpClient.ts` exports `apiUpload`, which sends multipart data without setting the multipart Content-Type header manually.
- `src/services/FileStorageService.ts` exposes upload, list, signed-download and delete operations.
- Uploads are not automatically retried because a timeout may happen after persistence; callers should list files before retrying.

## Verification still required

The database migration, private bucket, table, RLS flag and owner SELECT policy were verified directly after application. The following are not yet certified:
- Real authenticated upload/download/delete round-trip using two separate user accounts.
- Runtime validation of Storage object ownership and signed URL access.
- Mobile UI attachment-picker wiring and device-level upload testing.
- Railway deployment of the latest backend commit and production smoke tests.
- CI completion for the latest commits.

Do not expose the service-role key to the mobile app. Do not store raw camera, microphone or screen captures by default.
