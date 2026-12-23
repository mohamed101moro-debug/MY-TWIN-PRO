"""Canonical Expo push-token registration for MyTwin devices."""
from datetime import datetime, timezone


def register_expo_push_token(db, user_id: str, token: str, platform: str = "android") -> bool:
    if not token or not token.startswith(("ExponentPushToken[", "ExpoPushToken[")):
        raise ValueError("INVALID_EXPO_PUSH_TOKEN")
    now = datetime.now(timezone.utc).isoformat()
    profile = (
        db.table("profiles")
        .update({"push_token": token, "device_platform": platform, "push_token_updated_at": now})
        .eq("id", user_id).select("id").execute()
    )
    if not profile.data:
        raise LookupError("PROFILE_NOT_FOUND")
    existing = (
        db.table("user_devices").select("id")
        .eq("user_id", user_id).eq("player_id", token).limit(1).execute()
    )
    if existing.data:
        db.table("user_devices").update({
            "push_token": token, "platform": platform, "updated_at": now, "last_active": now
        }).eq("id", existing.data[0]["id"]).execute()
    else:
        db.table("user_devices").insert({
            "user_id": user_id, "player_id": token, "push_token": token,
            "platform": platform, "updated_at": now, "last_active": now
        }).execute()
    return True
