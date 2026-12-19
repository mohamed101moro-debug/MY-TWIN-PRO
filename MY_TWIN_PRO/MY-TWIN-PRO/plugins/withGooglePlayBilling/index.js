/** withGooglePlayBilling — جسر فوترة أصلي كامل (Google PBL 6.2.1) بلا مكتبات RN.
 *  يحقن: billing-ktx + إذن BILLING + BillingModule.kt + BillingPackage.kt + تسجيل في MainApplication. */
const { withAppBuildGradle, withAndroidManifest, withDangerousMod } = require('expo/config-plugins');
const fs = require('fs');
const path = require('path');
const BILLING_VERSION = '6.2.1';
const KOTLIN_MODULE = `package com.soulsync.mytwin

import com.android.billingclient.api.*
import com.facebook.react.bridge.*
import com.facebook.react.module.annotations.ReactModule

@ReactModule(name = BillingModule.NAME)
class BillingModule(reactContext: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactContext), PurchasesUpdatedListener {

    companion object { const val NAME = "BillingModule" }
    override fun getName(): String = NAME

    private var billingClient: BillingClient? = null
    private var purchasePromise: Promise? = null
    private var pendingProductId: String? = null

    private fun client(): BillingClient {
        billingClient?.let { if (it.isReady) return it }
        billingClient = BillingClient.newBuilder(reactApplicationContext)
            .setListener(this)
            .enablePendingPurchases()
            .build()
        return billingClient!!
    }

    private fun purchaseMap(purchase: Purchase): WritableMap {
        val map = Arguments.createMap()
        map.putString("purchaseToken", purchase.purchaseToken)
        map.putString("productId", purchase.products.firstOrNull() ?: pendingProductId ?: "")
        map.putInt("purchaseState", purchase.purchaseState)
        map.putBoolean("isAcknowledged", purchase.isAcknowledged)
        map.putString("orderId", purchase.orderId)
        return map
    }

    @ReactMethod
    fun startConnection(promise: Promise) {
        try {
            val c = client()
            if (c.isReady) { promise.resolve(true); return }
            c.startConnection(object : BillingClientStateListener {
                override fun onBillingSetupFinished(result: BillingResult) {
                    if (result.responseCode == BillingClient.BillingResponseCode.OK) promise.resolve(true)
                    else promise.reject("E_SETUP", result.debugMessage ?: "setup failed")
                }
                override fun onBillingServiceDisconnected() {
                    // The next operation re-establishes the connection via initializeIAP.
                }
            })
        } catch (e: Exception) { promise.reject("E_CONN", e.message, e) }
    }

    @ReactMethod
    fun queryProductDetails(productIds: ReadableArray, promise: Promise) {
        try {
            val ids = productIds.toArrayList().mapNotNull { it?.toString() }.distinct()
            if (ids.isEmpty()) { promise.resolve(Arguments.createArray()); return }
            val products = ids.map { id ->
                QueryProductDetailsParams.Product.newBuilder()
                    .setProductId(id)
                    .setProductType(BillingClient.ProductType.SUBS)
                    .build()
            }
            val params = QueryProductDetailsParams.newBuilder().setProductList(products).build()
            client().queryProductDetailsAsync(params) { result, details ->
                if (result.responseCode != BillingClient.BillingResponseCode.OK) {
                    promise.reject("E_PRODUCTS", result.debugMessage ?: "product query failed")
                    return@queryProductDetailsAsync
                }
                val array = Arguments.createArray()
                details.forEach { detail ->
                    val item = Arguments.createMap()
                    item.putString("productId", detail.productId)
                    item.putString("title", detail.title)
                    item.putString("description", detail.description)
                    val phase = detail.subscriptionOfferDetails
                        ?.firstOrNull()?.pricingPhases?.pricingPhaseList?.firstOrNull()
                    if (phase != null) {
                        item.putString("formattedPrice", phase.formattedPrice)
                        item.putString("priceCurrencyCode", phase.priceCurrencyCode)
                        item.putDouble("priceAmountMicros", phase.priceAmountMicros.toDouble())
                        item.putString("billingPeriod", phase.billingPeriod)
                    }
                    array.pushMap(item)
                }
                promise.resolve(array)
            }
        } catch (e: Exception) { promise.reject("E_PRODUCTS", e.message, e) }
    }

    @ReactMethod
    fun launchBillingFlow(productId: String, promise: Promise) {
        try {
            val c = client()
            purchasePromise = promise
            pendingProductId = productId
            val query = QueryProductDetailsParams.newBuilder().setProductList(
                listOf(QueryProductDetailsParams.Product.newBuilder()
                    .setProductId(productId)
                    .setProductType(BillingClient.ProductType.SUBS)
                    .build())
            ).build()
            c.queryProductDetailsAsync(query) { result, details ->
                if (result.responseCode != BillingClient.BillingResponseCode.OK) {
                    purchasePromise?.reject("E_PRODUCTS", result.debugMessage ?: "product query failed")
                    purchasePromise = null
                    pendingProductId = null
                    return@queryProductDetailsAsync
                }
                val product = details.firstOrNull()
                if (product == null) {
                    purchasePromise?.reject("E_SKU", "subscription product not found")
                    purchasePromise = null
                    pendingProductId = null
                    return@queryProductDetailsAsync
                }
                val offer = product.subscriptionOfferDetails?.firstOrNull()
                if (offer == null) {
                    purchasePromise?.reject("E_OFFER", "no eligible subscription offer")
                    purchasePromise = null
                    pendingProductId = null
                    return@queryProductDetailsAsync
                }
                val activity = currentActivity
                if (activity == null) {
                    purchasePromise?.reject("E_ACTIVITY", "no current activity")
                    purchasePromise = null
                    pendingProductId = null
                    return@queryProductDetailsAsync
                }
                val productParams = BillingFlowParams.ProductDetailsParams.newBuilder()
                    .setProductDetails(product)
                    .setOfferToken(offer.offerToken)
                    .build()
                val flow = BillingFlowParams.newBuilder()
                    .setProductDetailsParamsList(listOf(productParams))
                    .build()
                activity.runOnUiThread {
                    val launchResult = c.launchBillingFlow(activity, flow)
                    if (launchResult.responseCode != BillingClient.BillingResponseCode.OK) {
                        purchasePromise?.reject("E_LAUNCH", launchResult.debugMessage ?: "launch failed")
                        purchasePromise = null
                        pendingProductId = null
                    }
                }
            }
        } catch (e: Exception) {
            purchasePromise = null
            pendingProductId = null
            promise.reject("E_BILLING", e.message, e)
        }
    }

    override fun onPurchasesUpdated(result: BillingResult, purchases: MutableList<Purchase>?) {
        val promise = purchasePromise ?: return
        purchasePromise = null
        when (result.responseCode) {
            BillingClient.BillingResponseCode.OK -> {
                val purchase = purchases?.firstOrNull()
                if (purchase == null) {
                    promise.reject("E_PURCHASE_EMPTY", "Google Play returned no purchase")
                } else {
                    promise.resolve(purchaseMap(purchase))
                }
            }
            BillingClient.BillingResponseCode.USER_CANCELED ->
                promise.reject("E_USER_CANCELED", "cancelled")
            else -> promise.reject("E_PURCHASE", result.debugMessage ?: "purchase failed")
        }
        pendingProductId = null
    }

    @ReactMethod
    fun acknowledgePurchase(token: String, promise: Promise) {
        try {
            val params = AcknowledgePurchaseParams.newBuilder()
                .setPurchaseToken(token)
                .build()
            client().acknowledgePurchase(params) { result ->
                if (result.responseCode == BillingClient.BillingResponseCode.OK) promise.resolve(true)
                else promise.reject("E_ACK", result.debugMessage ?: "acknowledgement failed")
            }
        } catch (e: Exception) { promise.reject("E_ACK", e.message, e) }
    }

    @ReactMethod
    fun queryPurchases(promise: Promise) {
        try {
            val params = QueryPurchasesParams.newBuilder()
                .setProductType(BillingClient.ProductType.SUBS)
                .build()
            client().queryPurchasesAsync(params) { result, purchases ->
                if (result.responseCode != BillingClient.BillingResponseCode.OK) {
                    promise.reject("E_RESTORE", result.debugMessage ?: "purchase restore query failed")
                    return@queryPurchasesAsync
                }
                val array = Arguments.createArray()
                purchases.forEach { array.pushMap(purchaseMap(it)) }
                promise.resolve(array)
            }
        } catch (e: Exception) { promise.reject("E_RESTORE", e.message, e) }
    }

    @ReactMethod
    fun endConnection(promise: Promise) {
        try {
            billingClient?.endConnection()
            billingClient = null
            purchasePromise = null
            pendingProductId = null
            promise.resolve(true)
        } catch (e: Exception) { promise.reject("E_DISCONNECT", e.message, e) }
    }
}
`;
const KOTLIN_PACKAGE = `package com.soulsync.mytwin

import com.facebook.react.ReactPackage
import com.facebook.react.bridge.NativeModule
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.uimanager.ViewManager

class BillingPackage : ReactPackage {
    override fun createNativeModules(reactContext: ReactApplicationContext): List<NativeModule> =
        listOf(BillingModule(reactContext))
    override fun createViewManagers(reactContext: ReactApplicationContext): List<ViewManager<*, *>> = emptyList()
}
`;
module.exports = function withGooglePlayBilling(config) {
  config = withAppBuildGradle(config, (cfg) => {
    if (!cfg.modResults.contents.includes('billing-ktx')) {
      cfg.modResults.contents = cfg.modResults.contents.replace(
        /dependencies\s*\{/,
        "dependencies {\n    implementation 'com.android.billingclient:billing-ktx:" + BILLING_VERSION + "'"
      );
    } else {
      cfg.modResults.contents = cfg.modResults.contents.replace(/billing-ktx:[\d.]+/, 'billing-ktx:' + BILLING_VERSION);
    }
    return cfg;
  });
  config = withAndroidManifest(config, (cfg) => {
    const perms = cfg.modResults.manifest['uses-permission'] || [];
    if (!perms.some((p) => p.$['android:name'] === 'com.android.vending.BILLING')) {
      perms.push({ $: { 'android:name': 'com.android.vending.BILLING' } });
      cfg.modResults.manifest['uses-permission'] = perms;
    }
    return cfg;
  });
  config = withDangerousMod(config, ['android', (cfg) => {
    const pkg = 'com.soulsync.mytwin';
    const dir = path.join(cfg.modRequest.projectRoot, 'android', 'app', 'src', 'main', 'java', ...pkg.split('.'));
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'BillingModule.kt'), KOTLIN_MODULE);
    fs.writeFileSync(path.join(dir, 'BillingPackage.kt'), KOTLIN_PACKAGE);
    const mainPath = path.join(dir, 'MainApplication.kt');
    if (fs.existsSync(mainPath)) {
      let m = fs.readFileSync(mainPath, 'utf-8');
      if (!m.includes('BillingPackage()')) {
        m = m.replace('return PackageList(this).packages',
          'val packages = PackageList(this).packages\n        packages.add(BillingPackage())\n        return packages');
        fs.writeFileSync(mainPath, m);
      }
    }
    return cfg;
  }]);
  return config;
};
