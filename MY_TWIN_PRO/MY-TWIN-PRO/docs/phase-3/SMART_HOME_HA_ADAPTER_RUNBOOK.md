# Smart Home — Home Assistant v1 adapter runbook

## Execution boundary

The Smart Home command interpreter is proposal-only. Physical actions are available only through the authenticated Home Assistant adapter and the shared Execution Gateway. A device action is never sent directly from the mobile client.

The backend requires all of the following before discovery or control is enabled:
- An HTTPS Home Assistant base URL.
- A long-lived Home Assistant access token stored only as a Railway secret.
- The one MyTwin account ID authorized to control this Home Assistant instance.
- A non-empty explicit allowlist of entity IDs. Empty allowlists disable the adapter.

## Required Railway backend variables

| Variable | Required value |
|---|---|
| `HOME_ASSISTANT_URL` | HTTPS URL, e.g. `https://home.example.com` |
| `HOME_ASSISTANT_TOKEN` | Home Assistant long-lived access token |
| `HOME_ASSISTANT_OWNER_USER_ID` | Exact authenticated Supabase user ID authorized for this HA instance |
| `HOME_ASSISTANT_ALLOWED_ENTITY_IDS` | Comma-separated exact entity IDs, e.g. `light.living_room,switch.office` |

Do not put the token in source code, Expo configuration, mobile storage, logs, or issue comments.

## Safety controls

- HTTPS is mandatory.
- The owner ID is checked before every Home Assistant request.
- Only exact allowlisted entity IDs are visible or controllable.
- Services are allowlisted and must match the entity domain.
- Service payload keys and numeric ranges are validated server-side.
- Every side-effecting tool action requires a persisted user approval.
- Approval records are scoped by both approval ID and authenticated user ID.
- The backend reads device state before execution and verifies resulting state afterward.
- Failed state verification is never reported as success.
- Confirmed actions are stored in the existing TCMA engine-output namespace; proposals are stored separately and never count as executed actions.
- WLED, ESPHome, and direct MQTT remain disabled in v1.

## Required external validation before enabling physical control

1. Configure the four Railway variables above.
2. Add only non-critical test entities to the allowlist first.
3. Confirm `/api/smart-home/devices` returns only those entities for the configured owner.
4. Confirm another authenticated account receives HTTP 403 and cannot discover or control those entities.
5. Request a harmless action, confirm the pending approval details, approve it, and verify both the physical device state and the server-side `verified` result.
6. Test deny, expiry, Home Assistant outage, invalid entity, invalid service, and failed post-action verification.
7. Expand the allowlist only after the preceding checks pass.

## Current release status

Code and mocked contract tests do not prove that a real Home Assistant instance or physical device is connected. Until the Railway variables are configured and the physical smoke test passes, the adapter must remain unavailable and no physical-control capability may be advertised as active.
