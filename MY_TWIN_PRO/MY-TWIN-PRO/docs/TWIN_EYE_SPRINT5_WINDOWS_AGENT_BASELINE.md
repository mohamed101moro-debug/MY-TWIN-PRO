# Twin Eye Sprint 5 — Windows Agent Repository Baseline

Date: 2026-12-19  
Branch: `main`  
Baseline commit: `e54fa611137c809f02d96160f076cf4ddc5e5890`

## Inventory findings

The current MyTwin repository is an Expo/React Native application with a Python FastAPI backend. The following relevant integration points already exist:

- Backend policy and execution: `backend/app/features/tools/execution_gateway.py`, `execution_policy.py`, `approval_service.py`, `tool_executor.py`.
- Persistent orchestration: `backend/app/features/tools/task_runtime.py` and `backend/app/api/routes/agent_task_runs.py`.
- Authenticated approval routes: `backend/app/api/routes/agent_approvals.py`.
- Consent and perception: `backend/app/api/routes/consent_routes.py`, `perception_snapshot.py`.
- Twin Eye model/context API: `backend/app/api/routes/twin_eye_ai.py`.
- Existing mobile integration facade: `src/services/TwinEyeIntegrationService.ts`.
- Existing cross-platform integration contracts: `docs/TWIN_EYE_MYTWIN_INTEGRATION.md`, `docs/TWIN_EYE_AI_CONNECTOR_API.md`.

No dedicated Windows desktop application, Windows agent host, device enrollment service, device-bound command channel, or Windows-specific test project was found in the repository root or the inspected source directories.

## Architectural decision

Do not place Windows OS execution inside the Expo mobile application or expose a general-purpose shell endpoint in the backend.

Sprint 5 must introduce a separately packaged Windows agent host that authenticates to MyTwin through a device-specific identity. The backend remains the policy authority; the desktop host is a constrained executor. A command is not executable merely because an AI model requested it.

## Required contracts before implementation expands

1. Device lifecycle: enroll, activate, rotate credentials, revoke, and uninstall/re-enroll.
2. Command envelope: immutable command ID, user ID, device ID, issued-at, expiry, nonce, capability, bounded arguments, and approval binding.
3. Authentication: device-bound signing key and server-side verification; no shared permanent secret embedded in the client.
4. Replay defense: unique nonce/request ID with bounded expiry and atomic server-side consumption.
5. Capability model: explicit allowlist, per-device scope, and deny-by-default.
6. Approval: bind approval to a canonical digest of the exact command envelope and its target device.
7. Execution: no arbitrary shell string; each capability has a typed argument schema and bounded output.
8. Safety: emergency stop, revocation propagation, local user-visible execution state, and audit evidence.
9. Privacy: no raw screen/audio/camera capture by default; explicit sensor consent and user-confirmed memory writes remain mandatory.

## Immediate implementation sequence

- S5.0: define threat model, protocol version, device lifecycle state machine, and canonical command serialization.
- S5.1: implement backend device registry and enrollment/revocation contracts with owner-scoped authorization.
- S5.2: implement signed command issuance/verification, expiry, nonce replay protection, and approval digest binding.
- S5.3: create the Windows agent host with a read-only health/status capability first.
- S5.4: add one narrowly scoped reversible capability (application launch) only after approval and audit tests pass.
- S5.5: package, sign, and validate on a real Windows device.

## Non-goals for this baseline

- No OS command execution has been enabled.
- No production device registration or credentials have been created.
- No Supabase schema was changed.
- No arbitrary shell, remote desktop, keylogging, stealth capture, or background surveillance capability is permitted.
- No Windows or Android agent is claimed to exist yet.

## Exit criteria for S5.0

- Threat model and protocol version are reviewed.
- Device and command state machines are documented.
- Canonical serialization and signature algorithm are selected with a supported, maintained cryptographic library.
- Negative test matrix is defined for forged, altered, expired, replayed, revoked, wrong-user, wrong-device, and approval-mismatch commands.

This baseline is the first Sprint 5 deliverable. It deliberately establishes the security contract before enabling any desktop action.
