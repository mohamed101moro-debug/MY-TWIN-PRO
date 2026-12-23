import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, Platform } from 'react-native';
import { apiGet, apiPost } from '../lib/httpClient';
import { useAppTheme } from '../engine/colors';
import { useRTL } from '../lib/useRTL';
import { useRouter } from 'expo-router';
import ShaderBeing from '../src/components/conscious/ShaderBeing';
import { loadSubscriptionProducts, PRODUCT_IDS, purchaseSubscription, restorePurchases } from '../lib/iapService';
import { useTwinStore } from '../store/useTwinStore';
const DEMO_PRESENCE: any = {
  emotion: 'calm',
  energy: 0.72,
  fieldSpeed: 0.42,
  turbulence: 0.2,
  orbitality: 0.68,
  fieldRadius: 1,
  fieldOpacity: 0.88,
  breathing: 0.5,
  pulse: 0.35,
  eyeOpenness: 0.86,
  eyeGlow: 0.9,
  pupilSize: 0.42,
  gazeX: 0,
  gazeY: 0,
  warmth: 0.45,
  attention: 0.62,
  anticipation: 0.3,
  voiceLevel: 0.05,
  colorA: { r: 155, g: 111, b: 255 },
  colorB: { r: 70, g: 139, b: 255 },
  eyeColor: { r: 232, g: 222, b: 255 },
};

export default function Paywall() {
  const { colors } = useAppTheme(); const rtl = useRTL(); const router = useRouter();
  const userId = useTwinStore(s => s.userId) || '';
  const [ov, setOv] = useState<any>(null);
  const [toast, setToast] = useState('');
  const [storePrices, setStorePrices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const billingReady = ov?.billing_enabled === true && Platform.OS === 'android';
  const refresh = useCallback(async () => {
    try {
      const overview: any = await apiGet('/api/economy/overview');
      setOv(overview);
      if (Platform.OS === 'android' && overview?.billing_enabled === true) {
        const products: any[] = await loadSubscriptionProducts();
        const prices: Record<string, string> = {};
        for (const product of products) {
          if (product?.productId && product?.formattedPrice) {
            prices[product.productId] = product.formattedPrice;
          }
        }
        setStorePrices(prices);
      } else {
        setStorePrices({});
      }
    } catch {}
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  const buy = async (plan: any) => {
    if (busy) return;
    if (!userId) { setToast(rtl.isRTL ? 'سجّل الدخول أولًا' : 'Please sign in first'); return; }
    if (Platform.OS !== 'android') { setToast(rtl.isRTL ? 'الشراء عبر App Store غير مفعّل بعد.' : 'App Store billing is not enabled yet.'); return; }
    if (!billingReady) { setToast(rtl.isRTL ? 'الشراء غير متاح مؤقتًا حتى اكتمال إعداد Google Play.' : 'Purchases are temporarily disabled until Google Play verification is configured.'); return; }
    setBusy(true);
    setToast(rtl.isRTL ? 'جارٍ التحقق من الشراء...' : 'Verifying purchase...');
    try {
      const result = await purchaseSubscription(plan.tier, userId);
      if (result.success) {
        setToast(rtl.isRTL ? 'تم التفعيل بعد التحقق من Google Play' : 'Activated after Google Play verification');
        await refresh();
      } else if (result.message === 'cancelled') {
        setToast(rtl.isRTL ? 'أُلغيت العملية' : 'Purchase cancelled');
      } else {
        setToast(result.message || (rtl.isRTL ? 'تعذر التحقق من الشراء' : 'Purchase verification failed'));
      }
    } catch (error: any) {
      setToast(String(error?.message || '').slice(0, 80));
    } finally {
      setBusy(false);
    }
  };
  const restore = async () => {
    if (busy) return;
    if (Platform.OS !== 'android') { setToast(rtl.isRTL ? 'استعادة App Store غير مفعّلة بعد.' : 'App Store restoration is not enabled yet.'); return; }
    if (!userId) { setToast(rtl.isRTL ? 'سجّل الدخول أولًا' : 'Please sign in first'); return; }
    setBusy(true);
    try {
      const result = await restorePurchases(userId);
      setToast(result.success
        ? (rtl.isRTL ? `تمت استعادة ${result.count} عملية شراء` : `Restored ${result.count} purchase(s)`)
        : (rtl.isRTL ? 'لا توجد مشتريات نشطة للاستعادة' : 'No active purchases to restore'));
      await refresh();
    } catch (error: any) {
      setToast(String(error?.message || '').slice(0, 80));
    } finally {
      setBusy(false);
    }
  };
  const canStartTrial = ov?.tier === 'free' && ov?.trial_used !== true && ov?.trial_active !== true;
  const startTrial = async () => {
    if (busy || !canStartTrial) return;
    setBusy(true);
    try {
      await apiPost('/api/economy/trial/start', {});
      setToast(rtl.isRTL ? 'تم تفعيل التجربة لمدة 3 أيام.' : 'Your 3-day trial is active.');
      await refresh();
    } catch (e: any) {
      setToast(String(e?.message || '').slice(0, 80));
    } finally {
      setBusy(false);
    }
  };
  return (
    <View style={[styles.wrap, { backgroundColor: colors.bg }]}>
      <View style={styles.head}>
        <Text style={[styles.title, { color: colors.text }]}>{rtl.isRTL ? 'ارتقِ بعلاقتك مع توأمك' : 'Elevate your Twin relationship'}</Text>
        <TouchableOpacity accessibilityRole="button" accessibilityLabel={rtl.isRTL ? "إغلاق صفحة الاشتراك" : "Close subscription page"} onPress={() => router.back()}><Text style={{ color: colors.accent, fontSize: 16 }}>✕</Text></TouchableOpacity>
      </View>
      {toast !== '' && <Text style={{ color: colors.gold, textAlign: 'center', marginBottom: 6 }}>{toast}</Text>}
      <ScrollView contentContainerStyle={{ paddingBottom: 40 }}>
      <View style={{ height: 190, alignItems: 'center', marginBottom: 4 }}><ShaderBeing presence={DEMO_PRESENCE} size={180} awaken={1} /></View>
        {(ov?.catalog || []).map((t: any) => {
          const current = ov?.tier === t.tier;
          return (
            <View key={t.tier} style={[styles.card, { backgroundColor: colors.card, borderColor: current ? colors.accent : colors.border }]}>
              <View style={styles.row}>
                <View>
                  <Text style={[styles.tier, { color: current ? colors.accent : colors.text }]}>{t.tier}{current ? ' ✓' : ''}</Text>
                  <Text style={{ color: colors.gold, fontSize: 13, fontStyle: 'italic', marginTop: 2 }}>{t.philosophy}</Text>
                </View>
                <View style={{ alignItems: 'flex-end' }}>
                  <Text style={{ color: colors.gold, fontWeight: '700', fontSize: 16 }}>
                    {t.price === 0
                      ? (rtl.isRTL ? 'مجاني' : 'Free')
                      : (storePrices[PRODUCT_IDS[t.tier]] ||
                        (billingReady
                          ? (rtl.isRTL ? 'السعر في Google Play' : 'Price in Google Play')
                          : (rtl.isRTL ? 'غير متاح حاليًا' : 'Unavailable')))}
                  </Text>
                  <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
                    {t.period === 'forever' ? '' : t.period === 'year' ? (rtl.isRTL ? '/سنة' : '/year') : t.period === '6months' ? (rtl.isRTL ? '/6 أشهر' : '/6mo') : (rtl.isRTL ? '/شهر' : '/mo')}
                  </Text>

                </View>
              </View>
              {t.features.map((f: string, i: number) => <Text key={i} style={{ color: colors.textSecondary, fontSize: 12, marginVertical: 2 }}>• {f}</Text>)}
              {t.price > 0 && !current && <TouchableOpacity accessibilityRole="button" accessibilityLabel={rtl.isRTL ? `اشترك في ${t.tier}` : `Subscribe to ${t.tier}`} disabled={!billingReady || busy} onPress={() => buy(t)} style={{ marginTop: 8, borderRadius: 12, paddingVertical: 8, alignItems: 'center', backgroundColor: billingReady ? colors.accent : colors.border, opacity: billingReady && !busy ? 1 : 0.65 }}><Text style={{ color: '#FFFFFF', fontWeight: '700', fontSize: 12 }}>{busy ? (rtl.isRTL ? 'جارٍ المعالجة...' : 'Processing...') : billingReady ? (rtl.isRTL ? 'اشترك الآن' : 'Subscribe') : (rtl.isRTL ? 'الشراء غير متاح حاليًا' : 'Purchases unavailable')}</Text></TouchableOpacity>}
            </View>
          );
        })}
        {canStartTrial && (
          <TouchableOpacity accessibilityRole="button" disabled={busy} onPress={startTrial} style={[styles.btn, { backgroundColor: colors.accent, opacity: busy ? 0.65 : 1 }]}>
            <Text style={{ color: '#FFFFFF', fontWeight: '700' }}>{rtl.isRTL ? '🎁 جرّب Premium لمدة 3 أيام' : '🎁 Try Premium for 3 days'}</Text>
          </TouchableOpacity>
        )}
        <TouchableOpacity accessibilityRole="button" disabled={busy || Platform.OS !== 'android'} onPress={restore} style={[styles.btn, { backgroundColor: colors.card, borderColor: colors.border, borderWidth: 1, opacity: busy || Platform.OS !== 'android' ? 0.65 : 1 }]}>
          <Text style={{ color: colors.textSecondary, fontWeight: '700' }}>{rtl.isRTL ? '♻️ استعادة مشتريات Google Play' : '♻️ Restore Google Play purchases'}</Text>
        </TouchableOpacity>

        {ov?.referral_code ? (
          <Text style={{ color: colors.textSecondary, textAlign: 'center', marginTop: 10 }}>
            {rtl.isRTL ? `كود الإحالة الخاص بك: ${ov.referral_code} — شاركه مع صديقك` : `Your referral code: ${ov.referral_code} — share it with a friend`}
          </Text>
        ) : null}
      </ScrollView>
    </View>
  );
}
const styles = StyleSheet.create({
  wrap: { flex: 1, paddingTop: 50 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 20, marginBottom: 12 },
  title: { fontSize: 20, fontWeight: '800' },
  card: { marginHorizontal: 16, marginBottom: 10, borderRadius: 18, borderWidth: 1, padding: 14 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 6 },
  tier: { fontSize: 16, fontWeight: '800', textTransform: 'capitalize' },
  btn: { marginHorizontal: 16, marginTop: 10, borderRadius: 16, padding: 14, alignItems: 'center' },
});
