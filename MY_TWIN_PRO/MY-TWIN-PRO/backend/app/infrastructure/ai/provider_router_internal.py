"""Compatibility adapter for legacy orchestration; delegates to the canonical AI Gateway."""
from typing import Optional, Tuple

from app.infrastructure.ai.ai_gateway import ai_gateway


async def generate_with_fallback(
    prompt: str,
    language: str = "ar",
    prefer_internal: bool = True,
    task: str = "general",
    user_id: Optional[str] = None,
    tier: str = "free",
) -> Tuple[str, str]:
    if not isinstance(prompt, str) or not prompt.strip():
        return "اكتب ما تريد أن أساعدك فيه.", "fallback"
    try:
        response, provider = await ai_gateway.route(
            prompt=prompt,
            task=task,
            user_id=user_id,
            tier=tier,
        )
        if provider in {"local", "fallback"}:
            return response, "fallback"
        return response, provider
    except Exception:
        try:
            from app.infrastructure.ai.local_fallback import local_respond
            return local_respond(task), "fallback"
        except Exception:
            return "الخدمة غير متاحة مؤقتًا. حاول مرة أخرى.", "fallback"
