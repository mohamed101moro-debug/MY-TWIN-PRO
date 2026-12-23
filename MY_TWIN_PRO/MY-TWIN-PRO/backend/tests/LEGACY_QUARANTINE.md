# Historical legacy-test quarantine record

This file records the former quarantine decision. The quarantine has been resolved on the current phase-one test branch:

- `test_api_routes.py` now targets the active FastAPI root, health, chat, profile, and memory route contracts.
- `test_memory_engine.py` now tests the current TCMA importance and unified-memory interfaces; it no longer imports the removed `backend.memory_engine` module.
- Both modules are included in normal pytest collection. Do not add them to `collect_ignore` again.

The current test strategy and isolated integration-test requirements are documented in `TESTING.md`.
