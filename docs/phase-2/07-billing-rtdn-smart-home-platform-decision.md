# Phase 2 closure decision — Billing, RTDN and Smart Home

**Decision date:** 2026-12-20  
**Repository:** `mohamed101moro-debug/MY-TWIN-PRO`  
**Baseline inspected:** `c566226cd35b16447debde1500ce045166fa2e5a`

## 1. Google Play Billing — selected Android purchase provider

Google Play Billing remains the Android purchase provider. The app-side native Billing bridge and backend purchase-token verifier are present. The backend must continue to grant entitlements only after server-side verification with the Google Play Developer API; client purchase callbacks and RTDN payloads are not entitlement proof.

### Live configuration inspection

Railway production service `MY-TWIN-PRO` was inspected by variable name only; values were not exposed. The following required configuration was **not present**:

- `GOOGLE_SERVICE_ACCOUNT_JSON`
- `ANDROID_PACKAGE_NAME`

The current verifier defaults the package name to `com.soulsync.mytwin`, but production must use the exact Play Console application ID. The service account must have the Play Console permissions required to read subscription purchases and must be authorized for the Android Publisher API.

### Closure requirements

1. Confirm the exact application ID from Play Console.
2. Create/use a dedicated Google Cloud service account, enable Android Publisher API, and grant the minimum Play Console permissions needed for subscription verification.
3. Add the service-account JSON to Railway as `GOOGLE_SERVICE_ACCOUNT_JSON` and the exact application ID as `ANDROID_PACKAGE_NAME`. Do not commit either value to Git.
4. Verify a real Play test purchase and restore flow against the Play test track; confirm ownership, token replay protection, expiry, renewal, and acknowledgement behavior.
5. Do not enable purchase entitlements while the verifier is unconfigured; fail closed.

**Status: BLOCKED on Play Console / Google Cloud credentials and a real test purchase.** No placeholder variables were added and no purchase was simulated.

## 2. Real-time Developer Notifications (RTDN)

RTDN is a Google Play Developer Notifications integration delivered through Google Cloud Pub/Sub. The existing `POST /api/billing/rtdn` compatibility endpoint deliberately returns HTTP 501. It must remain disabled until an authenticated Pub/Sub push contract is implemented and verified.

### Required production design

- Configure a dedicated Pub/Sub topic and subscription for the Play Console app.
- Configure Play Console RTDN to publish to that topic.
- Use an authenticated push subscription with OIDC; validate the JWT signature, issuer, audience, expiry, and expected service-account identity.
- Validate the Pub/Sub envelope and decode the message defensively.
- Treat the notification as a signal only: retrieve the authoritative subscription state from the Google Play Developer API before changing entitlements.
- Make notification processing idempotent using the Play purchase token / notification identity and persist processing outcomes.
- Acknowledge only after durable processing; return retryable failures for transient verification or database errors.
- Add tests for invalid OIDC tokens, wrong audience, malformed payloads, duplicate delivery, out-of-order notifications, expired/revoked subscriptions, and successful renewals.

### Missing production configuration

Railway production does not currently list RTDN configuration such as `GOOGLE_PUBSUB_AUDIENCE` or a configured Pub/Sub push identity. No Pub/Sub topic/subscription identifiers or verified push identity were supplied by the repository or Railway variable inventory.

**Status: BLOCKED on Google Cloud Pub/Sub and Play Console setup, plus implementation and authenticated end-to-end validation.** The current 501 response is intentional fail-closed behavior, not a completed RTDN integration.

## 3. Smart Home — primary platform decision

**Selected primary platform: Home Assistant.**

Home Assistant is the single supported integration target for the first production device adapter. It provides a local-first control plane and a common entity/service model across multiple device vendors and protocols. WLED, ESPHome, Zigbee, Matter, and other device ecosystems should be connected through Home Assistant integrations rather than introducing separate MyTwin-specific provider adapters in this phase.

### Adapter boundary

- MyTwin backend is the only component holding the Home Assistant long-lived access token.
- The mobile client sends an authenticated intent to MyTwin; it never receives the Home Assistant token and never calls the Home Assistant API directly.
- The backend resolves a user-owned Home Assistant connection and an allow-listed entity/service pair.
- Every mutating operation requires an explicit user approval/consent decision, policy validation, and an auditable execution result.
- Read-only discovery and state refresh must be separated from device actuation.
- Timeouts, missing credentials, unavailable Home Assistant, unknown entities, and rejected services must return explicit failure; never report simulated success.
- No virtual/simulated device may be represented as a real connected device.
- Credentials must be stored encrypted server-side, scoped per user, and excluded from logs and API responses.

### Deferred

Direct WLED and ESPHome adapters, cloud vendor integrations, and device discovery over LAN from the Railway backend are deferred. A cloud-hosted backend cannot reliably discover devices on a user's private LAN without a local bridge/agent; Home Assistant is the bridge and integration boundary for v1.

**Status: PLATFORM SELECTED — Home Assistant.** This is an architecture decision only; the physical-device adapter remains unbuilt/unconfigured until a Home Assistant instance, per-user connection flow, credential storage, consent enforcement, and execution gateway are implemented and tested.

## 4. Phase 2 evidence and remaining release gates

At baseline commit `c566226cd35b16447debde1500ce045166fa2e5a`, GitHub Actions run #656 completed successfully:

- Backend compile, tests and architecture gates: success.
- Frontend typecheck and tests: success.
- Android native module compile, including generated app and `BillingModule`: success.
- Backend test summary: **199 passed, 12 skipped**. The 12 skips are integration tests because `MYTWIN_TEST_SUPABASE_URL` and `MYTWIN_TEST_SUPABASE_SERVICE_KEY` were empty in the workflow environment.

The Projects screen is registered in the Expo Router stack and is opened from the Living World UI. It uses `useProjectStore` for list/create/update/delete. Backend project operations derive the owner from the authenticated token and constrain reads, updates and deletes by both project ID and owner ID. Frontend CRUD contract and account-switch isolation tests, plus backend owner-isolation tests, are present.

### Not certified yet

- The current test run does **not** prove authenticated production CRUD: the integration Supabase secrets are absent and integration tests were skipped.
- Unit tests that call route functions with an explicit user ID are not a substitute for a real signed-in session.
- Production authenticated smoke tests require a dedicated, non-personal test account and a safe test-data lifecycle. Do not create or mutate production test users or records without that setup.
- The single remaining Supabase security warning observed during this review is leaked-password protection disabled. Enable it in Supabase Dashboard → Authentication → Settings → Password Security.

**Overall Phase 2 status: PARTIALLY CLOSED.** CI and Android Kotlin are green; Projects UI/API CRUD wiring and local ownership tests are present; Home Assistant is selected. Billing/RTDN and authenticated production smoke tests remain open pending external credentials and a dedicated test identity.

## Implementation status update — 2026-12-20

Home Assistant is now the only v1 adapter in code:
- GET /api/smart-home/devices is owner-bound and performs live discovery only when configured.
- POST /api/smart-home/device-action submits a structured action to the Execution Gateway; it returns an approval request and does not execute immediately.
- The registered device_control tool is marked high risk, requires approval, validates the entity/service/data allowlists, checks the configured owner, calls Home Assistant, then verifies the resulting state before reporting success.
- Device proposals and confirmed actions are stored in TCMA namespaces; proposals are never counted as completed actions.

**Current v1 deployment boundary:** this implementation uses one configured owner identity via HOME_ASSISTANT_OWNER_USER_ID, plus HOME_ASSISTANT_URL, HOME_ASSISTANT_TOKEN, and optional HOME_ASSISTANT_ALLOWED_ENTITY_IDS. It is not yet a multi-tenant per-user connection vault. Do not enable it until those Railway variables are configured and a real device test passes. The token must remain a Railway secret and must never be sent to the mobile client.
