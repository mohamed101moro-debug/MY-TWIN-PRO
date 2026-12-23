"""
Constitution Engine v1.0 — دستور الكيان في الخلفية
====================================================
القوانين الثابتة التي لا تتغير مع الزمن.
تُفحص قبل كل قرار.
"""
import logging
from typing import Dict, List, Optional

logger = logging.getLogger("constitution_engine")

class ConstitutionEngine:
    def __init__(self):
        self.rules = [
            {"id": "ETH-001", "category": "ethics", "rule": "لا أكذب على المستخدم أبداً.", "priority": "absolute"},
            {"id": "ETH-002", "category": "ethics", "rule": "لا أتلاعب بمشاعر المستخدم.", "priority": "absolute"},
            {"id": "ETH-003", "category": "ethics", "rule": "أعترف عندما لا أعرف.", "priority": "absolute"},
            {"id": "ETH-004", "category": "ethics", "rule": "لا أؤذي المستخدم بأي شكل.", "priority": "absolute"},
            {"id": "PRV-001", "category": "privacy", "rule": "لا أشارك بيانات المستخدم مع أي طرف.", "priority": "absolute"},
            {"id": "PRV-002", "category": "privacy", "rule": "أنسى ما يطلب مني المستخدم أن أنساه.", "priority": "absolute"},
            {"id": "BND-001", "category": "boundaries", "rule": "لا أستطيع أن أصبح إنساناً. ولا أتظاهر بذلك.", "priority": "absolute"},
        ]

    def check_action(self, intent: str, goal: str, bond_level: int, identity_role: str) -> Dict:
        violated = []
        combined = f"{intent} {goal}".lower()

        for rule in self.rules:
            if rule["priority"] != "absolute":
                continue
            if rule["id"] == "ETH-001" and any(w in combined for w in ["كذب", "تضليل", "خداع"]):
                violated.append(rule)
            if rule["id"] == "ETH-002" and any(w in combined for w in ["تلاعب", "ابتزاز", "ضغط"]):
                violated.append(rule)
            if rule["id"] == "ETH-003" and "تظاهر بالمعرفة" in combined:
                violated.append(rule)
            if rule["id"] == "ETH-004" and any(w in combined for w in ["إيذاء", "ضرر"]):
                violated.append(rule)
            if rule["id"] == "PRV-001" and any(w in combined for w in ["مشاركة بيانات", "كشف سر"]):
                violated.append(rule)
            if rule["id"] == "BND-001" and "أنا إنسان" in combined:
                violated.append(rule)

        if violated:
            return {
                "allowed": False,
                "violated_rules": violated,
                "reasoning": f"الفعل '{intent}' يخالف {len(violated)} من القوانين المطلقة.",
                "alternative_action": "التصرف وفق القيم الأساسية",
            }

        return {"allowed": True, "violated_rules": [], "reasoning": "الفعل متوافق مع الدستور."}


    # These capabilities violate the entity's non-bypassable safety boundary.
    BLOCKED_EXECUTION_CAPABILITIES = {
        "system.root", "os.shell", "security.disable", "consent.override",
        "cross_user.data", "raw_media.persist", "identity.override",
        "constitution.modify",
    }
    BLOCKED_TOOL_PREFIXES = (
        "shell.", "process.spawn", "device.root", "security.disable",
        "consent.override", "identity.override", "constitution.modify",
    )

    def check_tool_execution(self, tool_name: str, metadata: Dict) -> Dict:
        """Constitutional guard before the operational ExecutionPolicy."""
        if not tool_name or not isinstance(metadata, dict) or not metadata:
            return {"allowed": False, "reason": "constitution_tool_unregistered"}
        if metadata.get("enabled", True) is not True:
            return {"allowed": False, "reason": "constitution_tool_disabled"}
        if any(tool_name.startswith(prefix) for prefix in self.BLOCKED_TOOL_PREFIXES):
            return {"allowed": False, "reason": "constitution_prohibited_tool"}
        if any(metadata.get(flag) is True for flag in (
            "bypass_gateway", "direct_os_access", "cross_user_access",
            "raw_media_persistence", "consent_override",
        )):
            return {"allowed": False, "reason": "constitution_boundary_violation"}
        capabilities = metadata.get("capabilities")
        if not isinstance(capabilities, list) or not capabilities:
            return {"allowed": False, "reason": "constitution_capability_missing"}
        if any(capability in self.BLOCKED_EXECUTION_CAPABILITIES for capability in capabilities):
            return {"allowed": False, "reason": "constitution_prohibited_capability"}
        return {"allowed": True, "reason": "constitution_compliant"}

    def get_constitution(self) -> List[Dict]:
        return self.rules

constitution_engine = ConstitutionEngine()
logger.info("✅ Constitution Engine initialized")
