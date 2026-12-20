"""Build the single MyTwin identity context from its canonical identity service."""
import logging
from typing import Any, Dict

logger = logging.getLogger("twin_brain.identity")


async def get_identity_context(user_id: str, lang: str = "ar") -> Dict[str, Any]:
    if not user_id:
        raise ValueError("authenticated_user_required")

    from app.twin_state.identity_service import get_identity
    from app.twin_state.relationship_service import load as load_relationship

    identity = await get_identity(user_id, lang=lang)
    relationship = await load_relationship(user_id)

    if not isinstance(identity, dict):
        raise RuntimeError("canonical_twin_identity_unavailable")
    relationship = relationship if isinstance(relationship, dict) else {}

    return {
        "twin_name": str(identity.get("twin_name") or "MyTwin")[:80],
        "twin_gender": str(identity.get("twin_gender") or "unspecified")[:24],
        "personality": str(identity.get("personality") or "supportive")[:80],
        "evolution_stage": max(0, int(identity.get("evolution_stage", 0) or 0)),
        "traits": [
            str(value)[:80]
            for value in (identity.get("traits") or [])[:15]
            if isinstance(value, str)
        ],
        "personality_dna": identity.get("personality_dna") if isinstance(identity.get("personality_dna"), dict) else {},
        "bond_level": relationship.get("bond_level", 0),
        "phase": str(relationship.get("stage") or "stranger")[:40],
        "description": str(identity.get("description") or "")[:500],
        "identity_source": identity.get("identity_source"),
        "presentation_source": identity.get("presentation_source"),
    }
