# MyTwin private file storage

## Deployed database contract

- Target Supabase project: `nckgqvpocawknhkruhip` (My Twin, eu-central-1).
- Applied migrations: `20261219021821_private_user_file_storage`, `20261219022057_secure_trigger_search_paths_and_fk_indexes`, and `20261219022137_deduplicate_profiles_rls_policies`.
- Private Storage bucket: `mytwin-private-files` (`public=false`, maximum object size 20 MiB).
- Postgres table: `public.user_files`; metadata and SHA-256 only. File bytes remain in Storage.
- RLS is enabled on public tables, but the live production access model is now server-only: there are zero public policies and zero direct table grants to anon/authenticated/PUBLIC. The backend uses the service-role client only after validating the caller's JWT and active profile; all metadata queries must explicitly filter by the verified owner. Do not restore client table access without adding owner-scoped RLS policies and a separate security review.
- Object paths are generated server-side as `<auth-user-id>/<uuid>.<extension>`.
- Allowlisted types: JPEG, PNG, WebP, PDF, UTF-8 text/Markdown/CSV/JSON, DOCX, XLSX and PPTX.
- Download URLs are signed for five minutes.
- The migrations were applied to the connected MyTwin project on 2026-12-19. A separate staging project was not used for this operation. The second migration pins `search_path` for two trigger functions and adds indexes for four foreign keys. The third removes overlapping legacy profile policies and replaces them with four explicit authenticated owner-scoped policies using cached `auth.uid()` evaluation.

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
- Device-level upload/download/delete testing on Android; the picker and Files wing are wired in `app/living-world.tsx`.
- Authenticated production file round-trip and cross-account isolation tests; unauthenticated access is already verified to return HTTP 401.
- CI completion for the latest commits.

Do not expose the service-role key to the mobile app. Do not store raw camera, microphone or screen captures by default.

## Verification update — 2026-12-19

- The authenticated mobile screen integration is present in `app/living-world.tsx`: the file picker uploads through `FileStorageService`, the Files wing lists owner-scoped metadata, tap requests a five-minute signed URL, and long-press requests deletion after confirmation.
- Railway production confirms that unauthenticated `GET /api/files` returns HTTP 401 (verified on deployment commit `1310a66f32a5a803755999e7f22e5572c597f1fa`).
- The private bucket exists with `public=false`, a 20 MiB limit and the declared MIME allowlist. The bucket currently contains zero objects, so this is infrastructure verification, not proof of a real user upload.
- Still required: authenticated round-trip testing with two distinct user accounts, signed URL ownership checks, deletion/rollback checks, and Android device validation. No authenticated file object has been uploaded as part of this audit.


## Live security posture update — 2026-12-20

- Supabase live catalog: 43/43 public tables have RLS enabled; 0 public policies; 0 direct client table grants; service_role-only data plane.
- Storage buckets: mytwin-private-files is private with a 20 MiB limit and MIME allowlist; avatars is public and has no bucket-level size/MIME limit.
- No Storage policies were present in the live catalog. Private file access is routed through the backend service-role client after JWT owner validation.
- Signed download URLs expire after 300 seconds.
- The private file route/service remains responsible for validating file signature, size, MIME, owner, and metadata before returning a signed URL.
