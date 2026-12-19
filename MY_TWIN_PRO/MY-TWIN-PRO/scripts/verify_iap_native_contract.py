#!/usr/bin/env python3
"""Static contract gate for the custom Google Play Billing native bridge."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
plugin = (root / "plugins/withGooglePlayBilling/index.js").read_text(encoding="utf-8")
client = (root / "lib/iapService.ts").read_text(encoding="utf-8")
paywall = (root / "src/world/SoulObservatory/TwinPlusWing.tsx").read_text(encoding="utf-8")

required_plugin = {
    "product detail query method": "fun queryProductDetails(",
    "Google Play product details API": "queryProductDetailsAsync(",
    "subscription offer token": ".setOfferToken(offer.offerToken)",
    "native purchase token field": 'map.putString("purchaseToken", purchase.purchaseToken)',
    "native product ID field": 'map.putString("productId",',
    "native purchase state field": 'map.putInt("purchaseState", purchase.purchaseState)',
    "native acknowledgement state field": 'map.putBoolean("isAcknowledged", purchase.isAcknowledged)',
    "native restore method": "fun queryPurchases(",
    "native disconnect method": "fun endConnection(",
}
required_client = {
    "purchase pending guard": "purchase.purchaseState === 2",
    "purchase completed guard": "purchase.purchaseState !== 1",
    "restore token contract": "purchase.purchaseToken",
    "restore product contract": "purchase.productId",
}
required_paywall = {
    "store-localized price display": "formattedPrice",
    "Google Play price lookup": "loadSubscriptionProducts()",
}
missing = [f"plugin: {label}" for label, needle in required_plugin.items() if needle not in plugin]
missing += [f"client: {label}" for label, needle in required_client.items() if needle not in client]
missing += [f"paywall: {label}" for label, needle in required_paywall.items() if needle not in paywall]
if missing:
    raise SystemExit("FAIL: Google Play Billing contract mismatch: " + "; ".join(missing))
print(f"PASS: {len(required_plugin) + len(required_client) + len(required_paywall)} Google Play Billing bridge contract assertions")
