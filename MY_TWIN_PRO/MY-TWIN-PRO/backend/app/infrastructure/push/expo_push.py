"""Expo Push Sender — validate the Expo ticket body, not only HTTP status."""
import logging
import httpx

logger = logging.getLogger("expo_push")


async def send_push(token: str, title: str, body: str, data: dict = None) -> bool:
    if not token or not token.startswith(("ExponentPushToken[", "ExpoPushToken[")):
        return False
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                "https://exp.host/--/api/v2/push/send",
                json={"to": token, "title": title, "body": body, "sound": "default", "data": data or {}},
            )
        if response.status_code != 200:
            logger.warning("Expo push HTTP failure (%s)", response.status_code)
            return False
        ticket = response.json().get("data")
        if isinstance(ticket, dict):
            accepted = ticket.get("status") == "ok"
        elif isinstance(ticket, list):
            accepted = bool(ticket) and all(isinstance(item, dict) and item.get("status") == "ok" for item in ticket)
        else:
            accepted = False
        if not accepted:
            logger.warning("Expo push ticket was not accepted")
        return accepted
    except Exception as exc:
        logger.warning("Expo push failed (%s)", type(exc).__name__)
        return False
