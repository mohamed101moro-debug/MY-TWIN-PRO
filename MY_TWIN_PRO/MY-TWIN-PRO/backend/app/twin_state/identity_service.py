"""
Twin Identity Service v3.0 — canonical identity projection.

User-selected presentation attributes live in profiles.
MyTwin's evolving traits and identity progression live in
twin_internal_states.continuity_snapshot.identity, with personality_dna as
the canonical trait signal when no explicit trait list has been persisted.
The retired twin_states table is not referenced.
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger("identity_service")

DEFAULT_TRAITS = ["متفهم", "صبور", "ذكي", "دافئ", "مرح", "حكيم"]
DEFAULT_DNA = {
    "empathy": 0.85,
    "curiosity": 0.8,
    "humor": 0.5,
    "initiative": 0.6,
    "reflection": 0.9,
    "logic": 0.75,
    "creativity": 0.8,
    "calmness": 0.85,
}
DNA_LABELS = {
    "empathy": "متفهم",
    "curiosity": "فضولي",
    "humor": "مرح",
    "initiative": "مبادر",
    "reflection": "متأمل",
    "logic": "منطقي",
    "creativity": "مبدع",
    "calmness": "هادئ",
}
IDENTITY_TEMPLATES = {
    "ar": "أنا {twin_name}، رفيق رقمي {traits_desc}. أتعلم من تفاعلاتنا وأنمو معك كل يوم.",
    "en": "I am {twin_name}, a {traits_desc} digital companion. I learn from our interactions and grow with you daily.",
}


def _traits_from_dna(dna: Any) -> List[str]:
    values = dna if isinstance(dna, dict) else {}
    ranked = []
    for key, label in DNA_LABELS.items():
        try:
            score = max(0.0, min(1.0, float(values.get(key, DEFAULT_DNA[key]))))
        except (TypeError, ValueError):
            score = DEFAULT_DNA[key]
        if score >= 0.6:
            ranked.append((score, label))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [label for _score, label in ranked[:12]] or DEFAULT_TRAITS[:]


async def _load_from_db(user_id: str) -> Optional[Dict[str, Any]]:
    try:
        result = get_db().table("twin_internal_states").select(
            "personality_dna,continuity_snapshot,continuity_revision,maturity_level"
        ).eq("user_id", user_id).limit(1).execute()
        rows = getattr(result, "data", None) or []
        return dict(rows[0]) if rows else None
    except Exception as exc:
        logger.error("Canonical twin identity state unavailable (%s)", type(exc).__name__)
        raise RuntimeError("canonical_twin_identity_unavailable") from exc


async def _load_profile(user_id: str) -> Dict[str, Any]:
    try:
        result = get_db().table("profiles").select(
            "twin_name,twin_gender,twin_style,status,deleted_at"
        ).eq("id", user_id).limit(1).execute()
        rows = getattr(result, "data", None) or []
        if not rows:
            raise LookupError("twin_profile_missing")
        profile = dict(rows[0])
        if profile.get("status") != "active" or profile.get("deleted_at"):
            raise PermissionError("identity_owner_not_active")
        return profile
    except (LookupError, PermissionError):
        raise
    except Exception as exc:
        logger.error("Twin presentation profile unavailable (%s)", type(exc).__name__)
        raise RuntimeError("twin_profile_unavailable") from exc


async def _save_identity_state(user_id: str, state: Dict[str, Any]) -> None:
    """Persist identity progression into the canonical TwinInternalState row."""
    db = get_db()
    current = await _load_from_db(user_id) or {}
    snapshot = current.get("continuity_snapshot")
    snapshot = dict(snapshot) if isinstance(snapshot, dict) else {}
    identity = {
        "traits": list(state.get("traits") or DEFAULT_TRAITS)[:15],
        "evolution_stage": max(0, int(state.get("evolution_stage", 0) or 0)),
        "interaction_count": max(0, int(state.get("interaction_count", 0) or 0)),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    snapshot["identity"] = identity
    dna = current.get("personality_dna")
    dna = dict(dna) if isinstance(dna, dict) else dict(DEFAULT_DNA)
    db.table("twin_internal_states").upsert(
        {
            "user_id": user_id,
            "personality_dna": dna,
            "continuity_snapshot": snapshot,
            "continuity_revision": max(
                int(current.get("continuity_revision", 0) or 0),
                identity["evolution_stage"],
            ),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        on_conflict="user_id",
    ).execute()


async def _build_state(user_id: str, twin_name: str = "MyTwin") -> Dict[str, Any]:
    if not user_id:
        raise ValueError("authenticated_user_required")
    saved = await _load_from_db(user_id) or {}
    profile = await _load_profile(user_id)
    snapshot = saved.get("continuity_snapshot")
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    identity = snapshot.get("identity")
    identity = identity if isinstance(identity, dict) else {}
    dna = saved.get("personality_dna")
    dna = dna if isinstance(dna, dict) else dict(DEFAULT_DNA)

    traits = identity.get("traits")
    if not isinstance(traits, list) or not traits:
        traits = _traits_from_dna(dna)
    else:
        traits = [str(item)[:80] for item in traits[:15] if isinstance(item, str)]

    try:
        revision = max(0, int(saved.get("continuity_revision", 0) or 0))
        evolution_stage = max(0, int(identity.get("evolution_stage", revision) or 0))
        interaction_count = max(0, int(identity.get("interaction_count", 0) or 0))
    except (TypeError, ValueError):
        evolution_stage, interaction_count = 0, 0

    resolved_name = str(profile.get("twin_name") or twin_name or "MyTwin")[:80]
    state = {
        "traits": traits or DEFAULT_TRAITS[:],
        "evolution_stage": evolution_stage,
        "interaction_count": interaction_count,
        "twin_name": resolved_name,
        "twin_gender": str(profile.get("twin_gender") or "female")[:24],
        "personality": str(profile.get("twin_style") or "supportive")[:80],
        "personality_dna": dna,
        "identity_source": "twin_internal_states.continuity_snapshot.identity" if identity else "twin_internal_states.personality_dna",
        "continuity_revision": revision,
    }
    traits_str = "، ".join(state["traits"][:6])
    state["description_ar"] = IDENTITY_TEMPLATES["ar"].format(
        twin_name=resolved_name, traits_desc=traits_str
    )
    state["description_en"] = IDENTITY_TEMPLATES["en"].format(
        twin_name=resolved_name, traits_desc=traits_str
    )
    return state


async def get_identity(user_id: str, twin_name: str = "MyTwin", lang: str = "ar") -> Dict[str, Any]:
    state = await _build_state(user_id, twin_name)
    language = "en" if lang == "en" else "ar"
    return {
        "twin_name": state["twin_name"],
        "twin_gender": state["twin_gender"],
        "personality": state["personality"],
        "traits": state["traits"],
        "personality_dna": state["personality_dna"],
        "evolution_stage": state["evolution_stage"],
        "interaction_count": state["interaction_count"],
        "description": state.get(f"description_{language}", state["description_ar"]),
        "identity_source": state["identity_source"],
        "presentation_source": "profiles",
    }


async def evolve(user_id: str, new_trait: str, reflection: str = "") -> None:
    state = await _build_state(user_id)
    trait = str(new_trait or "").strip()[:80]
    if trait and trait not in state["traits"] and len(state["traits"]) < 15:
        state["traits"].append(trait)
    state["evolution_stage"] = int(state.get("evolution_stage", 0)) + 1
    state["interaction_count"] = int(state.get("interaction_count", 0)) + 1
    await _save_identity_state(user_id, state)
    logger.info(
        "Twin identity evolved for owner scope; stage=%s",
        state["evolution_stage"],
    )


async def get_traits(user_id: str) -> List[str]:
    return (await _build_state(user_id))["traits"]


async def get_evolution_stage(user_id: str) -> int:
    return (await _build_state(user_id))["evolution_stage"]


logger.info("Canonical Twin Identity Service initialized")
