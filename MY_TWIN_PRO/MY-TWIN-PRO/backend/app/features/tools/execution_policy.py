"""Default-deny policy for agent tools and future device actions."""
from typing import Any, Dict

SENSITIVE_PREFIXES = (
    "device.", "system.", "os.", "browser.", "camera.", "microphone.",
    "file.write", "file.delete", "message.send", "email.send",
    "payment.", "purchase.", "network.send",
)
SENSITIVE_CAPABILITIES = {
    "device.control", "os.execute", "browser.submit", "file.write",
    "file.delete", "message.send", "email.send", "payment.create",
    "purchase.create", "camera.capture", "microphone.capture",
}
KNOWN_CAPABILITIES = {
    "memory.read", "recommendations.read", "study.session",
    "business.generate", "code.generate", "coaching.session",
    "dream.analysis",
}


class ExecutionPolicy:
    def evaluate(self, tool_name: str, metadata: Dict[str, Any], tier: str) -> Dict[str, str]:
        if not tool_name or not isinstance(metadata, dict) or not metadata:
            return {"decision": "deny", "reason": "tool_not_registered", "risk_level": "critical"}

        if metadata.get("enabled", True) is not True:
            return {"decision": "deny", "reason": "tool_disabled", "risk_level": "critical"}

        risk = str(metadata.get("risk_level", "critical")).lower()
        if risk not in {"low", "medium", "high", "critical"}:
            return {"decision": "deny", "reason": "invalid_risk_classification", "risk_level": "critical"}

        allowed_tiers = metadata.get("allowed_tiers")
        if allowed_tiers and tier not in allowed_tiers:
            return {"decision": "deny", "reason": "tier_not_allowed", "risk_level": risk}

        capabilities = metadata.get("capabilities")
        if not isinstance(capabilities, list) or not capabilities:
            return {"decision": "deny", "reason": "capability_not_declared", "risk_level": risk}

        unknown = [cap for cap in capabilities if cap not in KNOWN_CAPABILITIES and cap not in SENSITIVE_CAPABILITIES]
        if unknown:
            return {"decision": "deny", "reason": "capability_not_allowlisted", "risk_level": risk}

        sensitive = (
            any(tool_name.startswith(prefix) for prefix in SENSITIVE_PREFIXES)
            or any(cap in SENSITIVE_CAPABILITIES for cap in capabilities)
        )
        if sensitive or risk in {"high", "critical"} or metadata.get("requires_approval") is True:
            return {"decision": "require_approval", "reason": "explicit_user_approval_required", "risk_level": risk}

        return {"decision": "allow", "reason": "policy_allowed", "risk_level": risk}


execution_policy = ExecutionPolicy()
