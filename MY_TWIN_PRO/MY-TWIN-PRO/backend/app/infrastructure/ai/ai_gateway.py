"""Single provider gateway shared by MyTwin and Twin Eye clients."""
import asyncio
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import aiohttp

logger = logging.getLogger("ai_gateway")

PROVIDER_ENV_KEYS = {
    "gemini": ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"),
    "gemini_image": ("GEMINI_IMAGE_API_KEY", "GEMINI_IMAGE_API_KEY_2"),
    "groq": ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3"),
    "openrouter": ("OPENROUTER_API_KEY", "OPENROUTER_API_KEY_2", "OPENROUTER_API_KEY_3"),
    "huggingface": ("HUGGINGFACE_API_KEY", "HUGGINGFACE_API_KEY_2", "HUGGINGFACE_API_KEY_3"),
}

TASK_ROUTING: Dict[str, List[Dict[str, str]]] = {
    "coding": [
        {"provider": "huggingface", "model": "deepseek-ai/deepseek-coder-33b-instruct"},
        {"provider": "openrouter", "model": "qwen/qwen-2.5-coder-32b-instruct"},
        {"provider": "gemini", "model": "gemini-2.5-flash"},
    ],
    "emotional": [
        {"provider": "huggingface", "model": "google/gemma-2-9b-it"},
        {"provider": "gemini", "model": "gemini-2.5-flash"},
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
    ],
    "business": [
        {"provider": "huggingface", "model": "mistralai/Mistral-7B-Instruct-v0.3"},
        {"provider": "openrouter", "model": "qwen/qwen-2.5-32b-instruct"},
        {"provider": "gemini", "model": "gemini-2.5-flash"},
    ],
    "study": [
        {"provider": "huggingface", "model": "mistralai/Mistral-7B-Instruct-v0.3"},
        {"provider": "gemini", "model": "gemini-2.5-flash"},
        {"provider": "openrouter", "model": "meta-llama/llama-4-maverick"},
    ],
    "coaching": [
        {"provider": "huggingface", "model": "google/gemma-2-9b-it"},
        {"provider": "gemini", "model": "gemini-2.5-flash"},
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
    ],
    "general": [
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
        {"provider": "gemini", "model": "gemini-2.5-flash"},
        {"provider": "openrouter", "model": "meta-llama/llama-4-maverick"},
    ],
    "image": [
        {"provider": "gemini_image", "model": "gemini-2.5-flash-exp-image-generation"},
    ],
}
LEAN_FIRST = {"huggingface", "groq"}
MAX_PARALLEL_MODELS = 3


class APIKeyManager:
    """Server-side provider key pool with strict quotas and per-key failure state."""

    def __init__(self):
        self._keys: Dict[str, List[Dict[str, object]]] = {provider: [] for provider in PROVIDER_ENV_KEYS}
        self._daily_limits = {
            "gemini": 1500,
            "gemini_image": 500,
            "groq": 1000,
            "openrouter": 200,
            "huggingface": 3000,
        }
        self._circuit_breaker: Dict[str, float] = {}
        self._reset = self._next_reset()
        self._load()

    @staticmethod
    def _next_reset() -> datetime:
        now = datetime.now(timezone.utc)
        return now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)

    def _load(self) -> None:
        for provider, variables in PROVIDER_ENV_KEYS.items():
            for variable in variables:
                key = os.getenv(variable, "").strip()
                if key:
                    self._keys[provider].append({"key": key, "usage": 0, "failures": 0})
        logger.info(
            "AI provider keys loaded: %s",
            {provider: len(keys) for provider, keys in self._keys.items()},
        )

    def _check_reset(self) -> None:
        if datetime.now(timezone.utc) < self._reset:
            return
        for keys in self._keys.values():
            for entry in keys:
                entry["usage"] = 0
                entry["failures"] = 0
        self._circuit_breaker.clear()
        self._reset = self._next_reset()

    def _provider_open(self, provider: str) -> bool:
        opened_until = self._circuit_breaker.get(provider)
        if opened_until is None:
            return False
        if time.monotonic() < opened_until:
            return True
        self._circuit_breaker.pop(provider, None)
        for entry in self._keys.get(provider, []):
            entry["failures"] = 0
        return False

    def is_available(self, provider: str) -> bool:
        self._check_reset()
        if self._provider_open(provider):
            return False
        limit = self._daily_limits.get(provider, 0)
        return any(
            int(entry["usage"]) < limit and int(entry["failures"]) < 3
            for entry in self._keys.get(provider, [])
        )

    def get_key(self, provider: str) -> Optional[str]:
        self._check_reset()
        if self._provider_open(provider):
            return None
        limit = self._daily_limits.get(provider, 0)
        available = [
            entry for entry in self._keys.get(provider, [])
            if int(entry["usage"]) < limit and int(entry["failures"]) < 3
        ]
        if not available:
            return None
        selected = min(available, key=lambda entry: int(entry["usage"]))
        selected["usage"] = int(selected["usage"]) + 1
        return str(selected["key"])

    def mark_success(self, provider: str, key: str) -> None:
        for entry in self._keys.get(provider, []):
            if entry["key"] == key:
                entry["failures"] = 0
                break

    def mark_failure(self, provider: str, key: str) -> None:
        entries = self._keys.get(provider, [])
        for entry in entries:
            if entry["key"] == key:
                entry["failures"] = int(entry["failures"]) + 1
                break
        if entries and all(int(entry["failures"]) >= 3 for entry in entries):
            self._circuit_breaker[provider] = time.monotonic() + 300

    def status(self) -> Dict[str, bool]:
        return {provider: self.is_available(provider) for provider in PROVIDER_ENV_KEYS}


class AIGateway:
    """One authoritative provider gateway; model choices are constrained by its catalog."""

    def __init__(self):
        self.key_manager = APIKeyManager()

    @staticmethod
    def _cache_key(
        user_id: Optional[str],
        prompt: str,
        task: str = "general",
        tier: str = "free",
        selected_model: Optional[str] = None,
    ) -> str:
        payload = "\0".join((user_id or "anonymous", task, tier, selected_model or "", prompt))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _task_entries(task: str) -> List[Dict[str, str]]:
        return TASK_ROUTING.get(task, TASK_ROUTING["general"])

    @staticmethod
    def _entry_id(entry: Dict[str, str]) -> str:
        return f"{entry['provider']}/{entry['model']}"

    def catalog(self, task: str = "general") -> List[Dict[str, object]]:
        entries = self._task_entries(task)
        result = []
        seen = set()
        for index, entry in enumerate(entries):
            model_id = self._entry_id(entry)
            if model_id in seen:
                continue
            seen.add(model_id)
            result.append({
                "id": model_id,
                "provider": entry["provider"],
                "model": entry["model"],
                "available": self.key_manager.is_available(entry["provider"]),
                "default_order": index + 1,
            })
        return result

    async def _execute_entry(
        self, entry: Dict[str, str], prompt: str
    ) -> Tuple[Optional[str], Optional[str], float]:
        provider, model = entry["provider"], entry["model"]
        key = self.key_manager.get_key(provider)
        if not key:
            return None, "provider_unavailable", 0.0
        started = time.monotonic()
        try:
            if provider == "huggingface":
                text = await self._hf(model, prompt, key)
            elif provider in ("groq", "openrouter"):
                text = await self._oai(provider, model, prompt, key)
            elif provider in ("gemini", "gemini_image"):
                text = await self._gemini(model, prompt, key)
            else:
                self.key_manager.mark_failure(provider, key)
                return None, "provider_unsupported", (time.monotonic() - started) * 1000

            if not isinstance(text, str) or len(text.strip()) <= 5:
                self.key_manager.mark_failure(provider, key)
                return None, "empty_provider_response", (time.monotonic() - started) * 1000

            self.key_manager.mark_success(provider, key)
            try:
                from app.infrastructure.ai.cost_tracker import cost_tracker
                cost_tracker.record_api_call(provider, model, key)
            except Exception:
                pass
            return text.strip(), None, (time.monotonic() - started) * 1000
        except Exception as exc:
            self.key_manager.mark_failure(provider, key)
            logger.warning("AI provider %s failed (%s)", provider, type(exc).__name__)
            return None, "provider_error", (time.monotonic() - started) * 1000

    async def route(
        self,
        prompt: str,
        task: str = "general",
        user_id: Optional[str] = None,
        tier: str = "free",
        selected_model: Optional[str] = None,
        use_cache: bool = True,
    ) -> Tuple[str, str]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt_required")
        resolved_task = task if task in TASK_ROUTING else "general"
        routing = list(self._task_entries(resolved_task))
        if selected_model:
            routing = [entry for entry in routing if self._entry_id(entry) == selected_model]
            if not routing:
                raise ValueError("selected_model_not_allowed_for_task")
        elif tier in ("free", "plus"):
            routing.sort(key=lambda entry: 0 if entry["provider"] in LEAN_FIRST else 1)

        cacheable = bool(user_id) and resolved_task not in {"emotional", "coaching"}
        cache_key = self._cache_key(user_id, prompt, resolved_task, tier, selected_model)
        if cacheable and use_cache:
            try:
                from app.infrastructure.cache.cache_service import get_ai_response
                hit = get_ai_response(cache_key)
                if isinstance(hit, str) and hit:
                    return hit, "cache"
            except Exception:
                pass

        for entry in routing:
            text, error_code, _latency = await self._execute_entry(entry, prompt)
            if text:
                if cacheable and use_cache:
                    try:
                        from app.infrastructure.cache.cache_service import cache_ai_response
                        cache_ai_response(cache_key, text, ttl=3600)
                    except Exception:
                        pass
                return text, entry["provider"]
            if selected_model:
                raise RuntimeError(error_code or "selected_model_failed")

        try:
            from app.infrastructure.ai.local_fallback import local_respond
            return local_respond(resolved_task), "local"
        except Exception:
            return "الخدمة غير متاحة مؤقتًا. حاول مرة أخرى.", "fallback"


    async def _stream_oai(self, provider: str, model: str, prompt: str, key: str):
        """Yield provider tokens from Groq/OpenRouter using the OpenAI stream protocol."""
        from openai import AsyncOpenAI
        base_url = "https://api.groq.com/openai/v1" if provider == "groq" else "https://openrouter.ai/api/v1"
        async with AsyncOpenAI(base_url=base_url, api_key=key, timeout=45.0) as client:
            stream = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.7,
                stream=True,
            )
            async for event in stream:
                if not event.choices:
                    continue
                delta = event.choices[0].delta
                text = getattr(delta, "content", None)
                if isinstance(text, str) and text:
                    yield text

    async def _stream_gemini(self, model: str, prompt: str, key: str):
        """Yield incremental Gemini text parts from the official SSE REST endpoint."""
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:streamGenerateContent?alt=sse&key={key}"
        )
        body = {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": 600, "temperature": 0.7}}
        timeout = aiohttp.ClientTimeout(total=60, connect=10, sock_read=30)
        buffer = ""
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=body) as response:
                if response.status != 200:
                    raise RuntimeError(f"gemini_stream_http_{response.status}")
                async for chunk in response.content.iter_any():
                    buffer += chunk.decode("utf-8", errors="ignore")
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        for candidate in payload.get("candidates", []):
                            for part in (candidate.get("content") or {}).get("parts", []):
                                text = part.get("text")
                                if isinstance(text, str) and text:
                                    yield text
                if buffer.strip().startswith("data:"):
                    try:
                        payload = json.loads(buffer.strip()[5:].strip())
                        for candidate in payload.get("candidates", []):
                            for part in (candidate.get("content") or {}).get("parts", []):
                                text = part.get("text")
                                if isinstance(text, str) and text:
                                    yield text
                    except (json.JSONDecodeError, TypeError):
                        pass

    async def stream(
        self,
        prompt: str,
        task: str = "general",
        user_id: Optional[str] = None,
        tier: str = "free",
        selected_model: Optional[str] = None,
    ):
        """Stream real model tokens. Never substitute a completed response as fake chunks."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt_required")
        resolved_task = task if task in TASK_ROUTING else "general"
        routing = list(self._task_entries(resolved_task))
        if selected_model:
            routing = [entry for entry in routing if self._entry_id(entry) == selected_model]
            if not routing:
                raise ValueError("selected_model_not_allowed_for_task")
        elif tier in ("free", "plus"):
            routing.sort(key=lambda entry: 0 if entry["provider"] in LEAN_FIRST else 1)

        for entry in routing:
            provider, model = entry["provider"], entry["model"]
            if provider not in {"groq", "openrouter", "gemini"}:
                continue
            key = self.key_manager.get_key(provider)
            if not key:
                continue
            emitted = False
            started = time.monotonic()
            try:
                if provider in {"groq", "openrouter"}:
                    stream = self._stream_oai(provider, model, prompt, key)
                else:
                    stream = self._stream_gemini(model, prompt, key)
                async for token in stream:
                    if not token:
                        continue
                    emitted = True
                    yield token
                if not emitted:
                    self.key_manager.mark_failure(provider, key)
                    if selected_model:
                        raise RuntimeError("selected_model_empty_stream")
                    continue
                self.key_manager.mark_success(provider, key)
                try:
                    from app.infrastructure.ai.cost_tracker import cost_tracker
                    cost_tracker.record_api_call(provider, model, key)
                except Exception:
                    pass
                logger.info("AI streaming completed via %s in %.0fms", provider, (time.monotonic() - started) * 1000)
                return
            except Exception as exc:
                self.key_manager.mark_failure(provider, key)
                logger.warning("AI streaming provider %s failed (%s)", provider, type(exc).__name__)
                if emitted:
                    raise RuntimeError("stream_interrupted") from exc
                if selected_model:
                    raise RuntimeError("selected_model_stream_failed") from exc
        raise RuntimeError("streaming_provider_unavailable")

    async def route_many(
        self,
        prompt: str,
        selected_models: List[str],
        task: str = "general",
        user_id: Optional[str] = None,
        tier: str = "free",
    ) -> List[Dict[str, object]]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt_required")
        if not 2 <= len(selected_models) <= MAX_PARALLEL_MODELS:
            raise ValueError("parallel_model_count_out_of_range")
        if len(set(selected_models)) != len(selected_models):
            raise ValueError("duplicate_models_not_allowed")

        resolved_task = task if task in TASK_ROUTING else "general"
        available_entries = {self._entry_id(entry): entry for entry in self._task_entries(resolved_task)}
        unknown = [model_id for model_id in selected_models if model_id not in available_entries]
        if unknown:
            raise ValueError("selected_model_not_allowed_for_task")

        async def execute(model_id: str) -> Dict[str, object]:
            entry = available_entries[model_id]
            text, error_code, latency_ms = await self._execute_entry(entry, prompt)
            return {
                "model_id": model_id,
                "provider": entry["provider"],
                "success": text is not None,
                "response": text,
                "latency_ms": round(latency_ms, 2),
                "error_code": error_code,
            }

        return await asyncio.gather(*(execute(model_id) for model_id in selected_models))

    async def generate(
        self, prompt: str, language: str = "ar", task: str = "general",
        user_id: Optional[str] = None, tier: str = "free",
    ) -> Optional[str]:
        try:
            text, _provider = await self.route(prompt, task, user_id, tier)
            return text
        except Exception:
            return None

    async def see(
        self, prompt: str, image_base64: str, mime_type: str = "image/jpeg"
    ) -> Optional[str]:
        if mime_type not in {"image/jpeg", "image/png", "image/webp"} or len(image_base64) > 12_000_000:
            return None
        key = self.key_manager.get_key("gemini")
        if not key:
            return None
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={key}"
        )
        body = {"contents": [{"parts": [
            {"text": prompt},
            {"inline_data": {"mime_type": mime_type, "data": image_base64}},
        ]}]}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url, json=body, timeout=aiohttp.ClientTimeout(total=25)
                ) as response:
                    if response.status != 200:
                        self.key_manager.mark_failure("gemini", key)
                        return None
                    data = await response.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    self.key_manager.mark_success("gemini", key)
                    return text
        except Exception as exc:
            self.key_manager.mark_failure("gemini", key)
            logger.warning("Gemini vision failed (%s)", type(exc).__name__)
            return None

    async def _hf(self, model: str, prompt: str, key: str) -> Optional[str]:
        url = f"https://api-inference.huggingface.co/models/{model}"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                headers=headers,
                json={"inputs": prompt, "parameters": {"max_new_tokens": 600, "temperature": 0.7}},
                timeout=aiohttp.ClientTimeout(total=25),
            ) as response:
                if response.status != 200:
                    return None
                data = await response.json()
                if isinstance(data, list) and data:
                    return data[0].get("generated_text", "")
                if isinstance(data, dict):
                    return data.get("generated_text", "")
                return None

    async def _oai(self, provider: str, model: str, prompt: str, key: str) -> Optional[str]:
        from openai import AsyncOpenAI
        base_url = "https://api.groq.com/openai/v1" if provider == "groq" else "https://openrouter.ai/api/v1"
        async with AsyncOpenAI(base_url=base_url, api_key=key, timeout=12.0) as client:
            response = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.7,
            )
        return response.choices[0].message.content if response.choices else None

    async def _gemini(self, model: str, prompt: str, key: str) -> Optional[str]:
        from google import genai
        client = genai.Client(api_key=key)
        loop = asyncio.get_running_loop()
        response = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: client.models.generate_content(model=model, contents=prompt),
            ),
            timeout=12,
        )
        return response.text if response else None


ai_gateway = AIGateway()
logger.info("AI Gateway v5.0 initialized (strict quotas, async providers, scoped cache, multi-model)")
