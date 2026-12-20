from fastapi.routing import APIRoute

from app.api.routes import api_router


def _normalize(path: str) -> str:
    normalized = path.rstrip("/")
    return normalized or "/"


def test_api_router_has_no_duplicate_method_path_pairs():
    seen = {}
    duplicates = []
    for route in api_router.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods or set():
            key = (method.upper(), _normalize(route.path))
            if key in seen:
                duplicates.append((key, seen[key], route.name))
            else:
                seen[key] = route.name
    assert not duplicates, f"Duplicate API routes detected: {duplicates}"


def test_core_mobile_api_contract_is_registered():
    registered = {
        (method.upper(), _normalize(route.path))
        for route in api_router.routes
        if isinstance(route, APIRoute)
        for method in (route.methods or set())
    }
    required = {
        ("POST", "/api/auth/refresh"),
        ("GET", "/api/billing/health"),
        ("POST", "/api/billing/verify"),
        ("POST", "/api/billing/purchase/verify"),
        ("POST", "/api/billing/rtdn"),
        ("GET", "/api/consent"),
        ("POST", "/api/consent"),
        ("POST", "/api/twin-eye/context"),
        ("GET", "/api/twin-eye/ai/catalog"),
        ("POST", "/api/twin-eye/ai/execute"),
        ("POST", "/api/twin-eye/memory/events"),
        ("POST", "/api/agent/runs"),
        ("GET", "/api/agent/runs/{run_id}"),
        ("POST", "/api/agent/runs/{run_id}/advance"),
        ("POST", "/api/agent/runs/{run_id}/cancel"),
        ("GET", "/api/agent/approvals"),
        ("POST", "/api/agent/approvals/{approval_id}/approve"),
        ("POST", "/api/agent/approvals/{approval_id}/deny"),
        ("GET", "/api/economy/balance"),
        ("GET", "/api/economy/energy/status"),
        ("GET", "/api/economy/overview"),
        ("POST", "/api/economy/push-token"),
        ("GET", "/api/system/status"),
        ("POST", "/api/perception/snapshot"),
        ("GET", "/api/ritual/next"),
        ("GET", "/api/memories"),
        ("GET", "/api/dreams/history/{user_id}"),
        ("POST", "/api/economy/rest"),
        ("POST", "/api/files"),
        ("GET", "/api/files"),
        ("GET", "/api/twin/state"),
        ("GET", "/api/goals"),
        ("GET", "/api/relationship/health"),
        ("GET", "/api/relationship/state"),
        ("GET", "/api/relationship/attachment"),
        ("GET", "/api/relationship/journey"),
        ("GET", "/api/self/narrative"),
        ("POST", "/api/business/generate-ideas"),
        ("POST", "/api/business/analyze-market"),
        ("POST", "/api/business/feasibility"),
        ("POST", "/api/business/canvas"),
        ("POST", "/api/business/marketing-plan"),
        ("POST", "/api/business/pricing"),
        ("POST", "/api/business/growth-plan"),
        ("POST", "/api/business/build-brand"),
        ("POST", "/api/business/assess-risks"),
        ("POST", "/api/business/full-plan"),
        ("POST", "/api/code-lab/analyze-idea"),
        ("POST", "/api/code-lab/review-code"),
        ("POST", "/api/code-lab/start-project"),
        ("POST", "/api/code-lab/generate-devops"),
        ("GET", "/api/dreams/dna/{user_id}"),
        ("GET", "/api/dreams/patterns/{user_id}"),
        ("GET", "/api/dreams/symbols"),
        ("GET", "/api/dreams/forecast/{user_id}"),
        ("POST", "/api/life-coach/assess-goal"),
        ("POST", "/api/life-coach/decision"),
        ("POST", "/api/life-coach/career"),
        ("POST", "/api/life-coach/relationship"),
        ("GET", "/api/smart-home/environment/{user_id}"),
        ("POST", "/api/smart-home/automation/suggest"),
        ("GET", "/api/smart-home/predictions/{user_id}"),
        ("POST", "/api/study/start"),
        ("POST", "/api/creator/outline"),
        ("POST", "/api/creator/edit/rewrite"),
        ("POST", "/api/creator/edit/compress"),
        ("POST", "/api/creator/edit/expand"),
        ("POST", "/api/creator/edit/grammar"),
        ("POST", "/api/creator/edit/tone-shift"),
        ("POST", "/api/creator/seo/optimize"),
        ("POST", "/api/creator/seo/keywords"),
        ("POST", "/api/creator/seo/meta"),
        ("POST", "/api/creator/ad-copy"),
        ("POST", "/api/creator/story/character"),
        ("POST", "/api/creator/story/dialogue"),
        ("POST", "/api/creator/research"),
        ("POST", "/api/creator/fact-check"),
        ("POST", "/api/creator/calendar"),
        ("POST", "/api/creator/critic/review"),
        ("POST", "/api/creator/repurpose"),
        ("POST", "/api/image-lab/enhance-prompt"),
        ("POST", "/api/image-lab/analyze"),
        ("POST", "/api/image-lab/edit"),
        ("POST", "/api/study/questions"),
        ("POST", "/api/study/end"),
        ("POST", "/api/life-coach/session"),
        ("POST", "/api/life-coach/nutrition"),
        ("POST", "/api/life-coach/fitness"),
        ("POST", "/api/creator/write"),
        ("POST", "/api/pass/tasks/create"),
        ("GET", "/api/pass/tasks"),
        ("POST", "/api/pass/tasks/complete"),
        ("POST", "/api/pass/tasks/reopen"),
        ("POST", "/api/code-lab/generate-code"),
        ("POST", "/api/code-lab/debug"),
        ("GET", "/api/stats/dashboard"),
        ("GET", "/api/recommendations/daily"),
        ("POST", "/api/smart-home/command"),
        ("GET", "/api/smart-home/status"),
        ("POST", "/api/image-lab/generate"),
        ("POST", "/api/dreams/interpret"),
        ("POST", "/api/awareness/register-player"),
        ("POST", "/api/projects"),
        ("GET", "/api/projects"),
        ("GET", "/api/projects/{project_id}"),
        ("PUT", "/api/projects/{project_id}"),
        ("DELETE", "/api/projects/{project_id}"),
        ("POST", "/api/vision/describe"),
        ("POST", "/api/vision/place-aware"),
        ("POST", "/api/stt/transcribe"),
        ("POST", "/api/tts"),
    }
    missing = sorted(required - registered)
    assert not missing, f"Required mobile API routes are missing: {missing}"
