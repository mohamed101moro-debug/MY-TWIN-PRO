import React, { useState, useEffect } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, ScrollView, Alert, ActivityIndicator, Platform } from 'react-native';
import { useTwinStore } from '../../../store/useTwinStore';
import { useRTL } from '../../../lib/useRTL';
import { SPACE, RADIUS } from '../../../src/design/tokens/spacing';
import { subscriptionService } from '../../services/SubscriptionService';
import { adService, AdStatus } from '../../services/AdService';
import { explorerPassBridge } from '../../services/ExplorerPassBridge';
import { economyEngine, SoulPointsBalance } from '../../services/EconomyEngine';
import { PlanTier } from '../../services/CommercePlugin';
import { loadSubscriptionProducts, PRODUCT_IDS } from '../../../lib/iapService';
import { Crown, Star, CheckCircle2, Brain, Zap, Sparkles, ArrowRight, RefreshCw, Play, Gift, TrendingUp, Battery, BatteryWarning, BatteryFull } from 'lucide-react-native';

interface Plan {
  id: PlanTier; name: string; period: string;
  billingNote: string; color: string;
  tagline_ar: string; tagline_en: string;
  experienceLevel: number;
  popular?: boolean; highlight?: boolean;
  features_ar: string[]; features_en: string[];
}

const PLANS: Plan[] = [
  { id: 'free', name: 'Free', period: '', billingNote: '', color: '#94A3B8', tagline_ar: 'ابدأ رحلتك', tagline_en: 'Begin your journey', experienceLevel: 1,
    features_ar: ['١٥ رسالة يومياً', 'ذاكرة ٣ أيام', 'مذاكرة (مرة/يوم)', 'مكافآت يومية محلية'],
    features_en: ['15 messages/day', '3-day memory', 'Study (1x/day)', 'Local daily rewards'] },
  { id: 'plus', name: 'Plus', period: '/شهر', billingNote: 'تدفع شهرياً', color: '#F59E0B', tagline_ar: 'ذاكرة أعمق وتفاعل أكثر', tagline_en: 'Deeper memory and richer interaction', experienceLevel: 2, popular: true,
    features_ar: ['٥٠ رسالة يومياً', 'ذاكرة ٣٠ يوم', 'إنشاء صور', 'مزايا Plus بدون إعلانات مكافآت'],
    features_en: ['50 messages/day', '30-day memory', 'Image creation', 'Plus features without rewarded ads'] },
  { id: 'premium', name: 'Premium', period: '/شهر', billingNote: 'تدفع شهرياً', color: '#3B82F6', tagline_ar: 'رؤية وصوت وقدرات أوسع', tagline_en: 'Expanded vision, voice, and capabilities', experienceLevel: 3,
    features_ar: ['١٥٠ رسالة يومياً', 'ذاكرة ٩٠ يوم', 'صوت ElevenLabs', 'بدون إعلانات'],
    features_en: ['150 messages/day', '90-day memory', 'ElevenLabs Voice', 'No ads'] },
  { id: 'pro', name: 'Pro', period: '/٦ أشهر', billingNote: 'دفع كل 6 أشهر', color: '#8B5CF6', tagline_ar: 'قدرات متقدمة واستمرارية أعمق', tagline_en: 'Advanced capabilities and deeper continuity', experienceLevel: 4,
    features_ar: ['٥٠٠ رسالة يومياً', 'ذاكرة سنة', 'قدرات متقدمة وحدود موسعة', 'دعم VIP'],
    features_en: ['500 messages/day', '1-year memory', 'Advanced capabilities and expanded limits', 'VIP Support'] },
  { id: 'yearly', name: 'Yearly', period: '/سنة', billingNote: 'وفّر 16.6%', color: '#EC4899', tagline_ar: 'تجربة MyTwin الأوسع', tagline_en: 'The broadest MyTwin experience', experienceLevel: 5, highlight: true,
    features_ar: ['حتى ٩٩٩٩ رسالة يومياً', 'ذاكرة موسعة', 'أعلى حدود الاستخدام', 'تفاعل استباقي'],
    features_en: ['Up to 9,999 messages/day', 'Extended memory', 'Highest usage limits', 'Proactive interaction'] },
];

export default function TwinPlusWing() {
  const rtl = useRTL();
  const { tier, userId } = useTwinStore();
  const billingEnabled = economyEngine.getState()?.billingEnabled === true;
  const canPurchaseOnPlatform = Platform.OS === 'android' && billingEnabled;
  const [loadingPlan, setLoadingPlan] = useState<string | null>(null);
  const [adStatus, setAdStatus] = useState<AdStatus | null>(null);
  const [restoringPurchases, setRestoringPurchases] = useState(false);
  const [loadingAd, setLoadingAd] = useState(false);
  const [soulBalance, setSoulBalance] = useState<SoulPointsBalance | null>(null);
  const [twinEnergy, setTwinEnergy] = useState<number>(0.5);
  const [storePrices, setStorePrices] = useState<Record<string, string>>({});
  const [energyMessage, setEnergyMessage] = useState<string>('');

  useEffect(() => {
    loadAll();
  }, []);

  const loadAll = async () => {
    if (!userId) return;
    await economyEngine.initialize(userId);
    const storeReady = economyEngine.getState()?.billingEnabled === true;
    if (Platform.OS === 'android' && storeReady) {
      try {
        const products: any[] = await loadSubscriptionProducts();
        const prices: Record<string, string> = {};
        for (const product of products) {
          if (product?.productId && product?.formattedPrice) {
            prices[product.productId] = product.formattedPrice;
          }
        }
        setStorePrices(prices);
      } catch {
        setStorePrices({});
      }
    } else {
      setStorePrices({});
    }
    const [status, balance] = await Promise.all([
      adService.getStatus(userId),
      Promise.resolve(economyEngine.getBalance()),
    ]);
    setAdStatus(status);
    setSoulBalance(balance);
    
    // ✅ جلب طاقة الكيان من economy API
    try {
      const { apiGet } = require('../../../lib/httpClient');
      const energyRes = await apiGet(`/api/economy/energy/status?user_id=${userId}`);
      if (energyRes?.energy !== undefined) {
        setTwinEnergy(energyRes.energy);
        setEnergyMessage(energyRes.recommendation || '');
      }
    } catch (e) {}
    
  };

  const handleSubscribe = async (plan: Plan) => {
    if (plan.id === 'free' || plan.id === tier || loadingPlan || !userId || !canPurchaseOnPlatform) return;
    setLoadingPlan(plan.id);
    try {
      const result = await subscriptionService.purchase(plan.id, userId);
      if (result.success) {
        try {
          const { apiGet } = require('../../../lib/httpClient');
          const energyRes = await apiGet('/api/economy/energy/status');
          if (energyRes?.energy !== undefined) {
            setTwinEnergy(energyRes.energy);
            setEnergyMessage('⚡ تم استعادة طاقة التوأم بعد الترقية.');
          }
        } catch {}
        await loadAll();
      } else if (!result.cancelled) {
        Alert.alert(
          rtl.isRTL ? 'تعذر إتمام الاشتراك' : 'Purchase unavailable',
          result.message || (rtl.isRTL ? 'تعذر التحقق من الشراء عبر Google Play.' : 'Google Play purchase verification failed.'),
        );
      }
    } catch (error: any) {
      Alert.alert(rtl.isRTL ? 'تعذر إتمام الاشتراك' : 'Purchase unavailable', String(error?.message || error).slice(0, 120));
    } finally {
      setLoadingPlan(null);
    }
  };

  const handleRestore = async () => {
    if (Platform.OS !== 'android') {
      Alert.alert(
        rtl.isRTL ? 'الاستعادة غير متاحة' : 'Restore unavailable',
        rtl.isRTL ? 'استعادة مشتريات App Store لم تُفعّل بعد.' : 'App Store purchase restoration is not enabled yet.',
      );
      return;
    }
    if (!userId) return;
    setRestoringPurchases(true);
    const result = await subscriptionService.restore(userId);
    setRestoringPurchases(false);
    Alert.alert('✅', result.success ? (rtl.isRTL ? 'تم استعادة اشتراكك!' : 'Subscription restored!') : (rtl.isRTL ? 'لا توجد اشتراكات سابقة' : 'No previous purchases'));
  };

  const handleWatchAd = async (kind: 'energy' | 'capability' = 'energy') => {
    if (!userId || loadingAd) return;
    setLoadingAd(true);
    const reward = await adService.showAd(userId, kind, 'general');
    if (reward.success) {
      if (kind === 'energy') {
        try {
          const { apiGet } = require('../../../lib/httpClient');
          const energyRes = await apiGet('/api/economy/energy/status');
          if (energyRes?.energy !== undefined) {
            setTwinEnergy(energyRes.energy);
            setEnergyMessage(energyRes.recommendation || reward.livingMessage || '');
          }
        } catch {}
        Alert.alert('⚡', reward.livingMessage || (rtl.isRTL
          ? 'تم تأكيد استعادة الطاقة من الخادم.'
          : 'Energy restoration was confirmed by the server.'));
      } else {
        Alert.alert('🎫', reward.livingMessage || (rtl.isRTL
          ? `تم تفعيل Explorer Pass لمدة ${explorerPassBridge.getRemainingMinutes()} دقيقة.`
          : `Explorer Pass activated for ${explorerPassBridge.getRemainingMinutes()} minutes.`));
      }
      await loadAll();
    } else {
      Alert.alert(
        rtl.isRTL ? 'المكافآت غير متاحة' : 'Rewards unavailable',
        reward.livingMessage || (rtl.isRTL ? 'لم يتم إضافة أي مكافأة. حاول لاحقًا.' : 'No reward was added. Please try again later.'),
      );
    }
    setLoadingAd(false);
  };

  const handleDailyLogin = async () => {
    if (!userId) return;
    if (await economyEngine.isDailyLoginClaimedToday(userId)) {
      Alert.alert('☀️', rtl.isRTL ? 'حصلت على مكافأة اليوم بالفعل.' : 'Daily reward already claimed.');
      return;
    }
    const newTotal = await economyEngine.claimDailyLogin(userId);
    
    Alert.alert('☀️', rtl.isRTL ? `+5 Soul Points! الرصيد: ${newTotal}` : `+5 Soul Points! Balance: ${newTotal}`);
    setSoulBalance(economyEngine.getBalance());
    loadAll();
  };

  // ✅ مكون عرض طاقة الكيان
  const EnergyDisplay = () => {
    const energyPercent = Math.round(twinEnergy * 100);
    const isLow = twinEnergy < 0.25;
    const isCritical = twinEnergy < 0.10;
    
    return (
      <View style={[styles.energyCard, { borderColor: isCritical ? '#EF444440' : isLow ? '#F59E0B40' : '#10B98140' }]}>
        <View style={styles.energyHeader}>
          {isCritical ? <BatteryWarning size={22} stroke="#EF4444" /> : isLow ? <Battery size={22} stroke="#F59E0B" /> : <BatteryFull size={22} stroke="#10B981" />}
          <Text style={[styles.energyTitle, { color: isCritical ? '#EF4444' : isLow ? '#F59E0B' : '#10B981' }]}>
            {rtl.isRTL ? 'طاقة التوأم' : 'Twin Energy'}
          </Text>
        </View>
        <View style={styles.energyBar}>
          <View style={[styles.energyFill, { width: `${energyPercent}%`, backgroundColor: isCritical ? '#EF4444' : isLow ? '#F59E0B' : '#10B981' }]} />
        </View>
        <Text style={styles.energyPercent}>{energyPercent}%</Text>
        {energyMessage ? <Text style={styles.energyMessage}>{energyMessage}</Text> : null}
        {isLow && tier === 'free' && adStatus?.ads_available && (
          <TouchableOpacity style={styles.watchAdForEnergy} onPress={() => handleWatchAd('energy')}>
            <Play size={14} stroke="#F59E0B" />
            <Text style={styles.watchAdForEnergyText}>{rtl.isRTL ? 'مشاهدة إعلان لاستعادة الطاقة' : 'Watch Ad to restore energy'}</Text>
          </TouchableOpacity>
        )}
      </View>
    );
  };

  return (
    <ScrollView style={styles.container} showsVerticalScrollIndicator={false}>
      <View style={styles.hero}>
        <View style={[styles.heroIcon, { backgroundColor: '#EC489920' }]}>
          <Crown size={36} stroke="#EC4899" />
        </View>
        <Text style={styles.heroTitle}>{rtl.isRTL ? 'اقتصاد العلاقة' : 'Relationship Economy'}</Text>
        <Text style={styles.heroSub}>{rtl.isRTL ? 'تكسب وأنت تعيش مع توأمك.' : 'Earn while you live with your Twin.'}</Text>

        {/* ✅ طاقة الكيان */}
        <EnergyDisplay />

        {/* Soul Points Balance */}
        {soulBalance && (
          <View style={styles.balanceCard}>
            <View style={styles.balanceRow}>
              <Zap size={20} stroke="#F59E0B" />
              <Text style={styles.balanceValue}>{soulBalance.total}</Text>
              <Text style={styles.balanceLabel}>Soul Points</Text>
            </View>
            <Text style={styles.balanceSub}>+{soulBalance.earned_today} اليوم | {soulBalance.lifetime} الإجمالي</Text>
          </View>
        )}

        <TouchableOpacity style={styles.restoreBtn} onPress={handleRestore} disabled={restoringPurchases}>
          {restoringPurchases ? <ActivityIndicator size="small" color="#A855F7" /> : <><RefreshCw size={14} stroke="#A855F7" /><Text style={styles.restoreText}>{rtl.isRTL ? 'استعادة الاشتراك' : 'Restore Purchase'}</Text></>}
        </TouchableOpacity>
      </View>

      {/* Explorer Pass Card */}
      {tier === 'free' && adStatus && adStatus.can_watch && (
        <View style={styles.adCard}>
          <View style={styles.adHeader}><Play size={18} stroke="#F59E0B" /><Text style={styles.adTitle}>{rtl.isRTL ? 'Explorer Pass' : 'Explorer Pass'}</Text></View>
          <Text style={styles.adDesc}>{rtl.isRTL ? `🎫 افتح كل القدرات لمدة ${adService.getPassDuration()} دقيقة.\n⭐ +10 Soul Points\n⚡ +20% طاقة` : `🎫 Unlock all capabilities for ${adService.getPassDuration()} min.\n⭐ +10 Soul Points\n⚡ +20% Energy`}</Text>
          <Text style={styles.adRemaining}>{adStatus.remaining_today} / {adService.getMaxDailyAds()} {rtl.isRTL ? 'متبقي اليوم' : 'remaining today'}</Text>
          <TouchableOpacity style={styles.adWatchBtn} onPress={() => handleWatchAd('capability')} disabled={loadingAd}>
            {loadingAd ? <ActivityIndicator size="small" color="#FFF" /> : <><Play size={16} stroke="#FFF" /><Text style={styles.adWatchText}>{rtl.isRTL ? 'مشاهدة' : 'Watch'}</Text></>}
          </TouchableOpacity>
        </View>
      )}

      {/* Daily Login Reward */}
      <TouchableOpacity style={styles.dailyLoginBtn} onPress={handleDailyLogin}>
        <Gift size={18} stroke="#10B981" />
        <Text style={styles.dailyLoginText}>{rtl.isRTL ? 'مكافأة تسجيل الدخول +5 Soul Points' : 'Daily Login Reward +5 Soul Points'}</Text>
      </TouchableOpacity>

      {!canPurchaseOnPlatform && (
        <View style={styles.billingNotice}>
          <Text style={styles.billingNoticeText}>
            {Platform.OS === 'android'
              ? (rtl.isRTL
                ? 'الاشتراكات غير مفعّلة على الخادم حاليًا. لن يتم تحصيل أي مبلغ.'
                : 'Subscriptions are not enabled on the server yet. No payment will be taken.')
              : (rtl.isRTL
                ? 'الشراء عبر App Store لم يُفعّل بعد.'
                : 'App Store billing is not enabled yet.')}
          </Text>
        </View>
      )}

      {/* Plans */}
      {PLANS.map(plan => {
        const isCurrent = tier === plan.id;
        const isLoading = loadingPlan === plan.id;
        return (
          <View key={plan.id} style={[styles.planCard, { borderColor: plan.color + '40' }, plan.highlight && { borderColor: plan.color, borderWidth: 2 }, isCurrent && { borderColor: '#10B981', borderWidth: 2 }]}>
            {plan.popular && !isCurrent && <View style={[styles.badge, { backgroundColor: plan.color }]}><Star size={11} stroke="#FFF" /><Text style={styles.badgeText}>{rtl.isRTL ? 'الأكثر شيوعاً' : 'Most Popular'}</Text></View>}
            {plan.highlight && !isCurrent && <View style={[styles.badge, { backgroundColor: plan.color }]}><Crown size={11} stroke="#FFF" /><Text style={styles.badgeText}>{rtl.isRTL ? 'أفضل قيمة' : 'Best Value'}</Text></View>}
            {isCurrent && <View style={[styles.badge, { backgroundColor: '#10B981' }]}><CheckCircle2 size={11} stroke="#FFF" /><Text style={styles.badgeText}>{rtl.isRTL ? 'مفعّلة' : 'Active'}</Text></View>}
            <Text style={[styles.planName, { color: plan.color }]}>{plan.name}</Text>
            <Text style={styles.planTagline}>{rtl.isRTL ? plan.tagline_ar : plan.tagline_en}</Text>
            <View style={styles.priceRow}>
              <Text style={styles.price}>
                {plan.id === 'free'
                  ? '$0'
                  : storePrices[PRODUCT_IDS[plan.id]] ||
                    (canPurchaseOnPlatform
                      ? (rtl.isRTL ? 'السعر يظهر في Google Play' : 'Price shown in Google Play')
                      : (Platform.OS === 'android'
                        ? (rtl.isRTL ? 'الاشتراك غير متاح حاليًا' : 'Subscriptions unavailable')
                        : (rtl.isRTL ? 'قريبًا على iOS' : 'Coming soon on iOS')))}
              </Text>
              <Text style={styles.period}>{plan.period}</Text>
            </View>
            {plan.billingNote ? <Text style={styles.billingNote}>{plan.billingNote}</Text> : null}
            <View style={styles.layersRow}><Brain size={13} stroke={plan.color} /><Text style={styles.layersText}>{rtl.isRTL ? 'مستوى القدرات:' : 'Capability level:'} {plan.experienceLevel}/5</Text></View>
            <View style={styles.featuresList}>{(rtl.isRTL ? plan.features_ar : plan.features_en).map((f, i) => (<View key={i} style={styles.featureRow}><CheckCircle2 size={14} stroke="#10B981" /><Text style={styles.featureText}>{f}</Text></View>))}</View>
            <TouchableOpacity style={[styles.subscribeBtn, { backgroundColor: isCurrent ? '#10B981' : plan.color }, (isCurrent || plan.id === 'free') && { opacity: 0.7 }]} onPress={() => handleSubscribe(plan)} disabled={isCurrent || plan.id === 'free' || isLoading || !canPurchaseOnPlatform}>
              {isLoading ? <ActivityIndicator color="#FFF" size="small" /> : <Text style={styles.subscribeText}>{isCurrent ? (rtl.isRTL ? 'مفعّلة ✓' : 'Active ✓') : plan.id === 'free' ? (rtl.isRTL ? 'الحالية' : 'Current') : !canPurchaseOnPlatform ? (rtl.isRTL ? 'غير متاح حاليًا' : 'Unavailable') : (rtl.isRTL ? 'اشترك الآن' : 'Subscribe')}</Text>}
            </TouchableOpacity>
          </View>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  hero: { alignItems: 'center', paddingVertical: SPACE.lg, gap: SPACE.sm },
  heroIcon: { width: 72, height: 72, borderRadius: 24, justifyContent: 'center', alignItems: 'center', marginBottom: SPACE.sm },
  heroTitle: { color: '#E8E0F0', fontSize: 20, fontWeight: '700', textAlign: 'center' },
  heroSub: { color: '#6B5B8A', fontSize: 13, textAlign: 'center' },
  // ✅ Energy Card
  energyCard: { backgroundColor: 'rgba(16,185,129,0.05)', borderRadius: RADIUS.card, borderWidth: 1, padding: SPACE.md, width: '100%', marginTop: SPACE.sm, marginBottom: SPACE.sm },
  energyHeader: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, marginBottom: SPACE.sm },
  energyTitle: { fontSize: 16, fontWeight: '700' },
  energyBar: { height: 12, backgroundColor: 'rgba(255,255,255,0.1)', borderRadius: 6, overflow: 'hidden', marginBottom: SPACE.xs },
  energyFill: { height: '100%', borderRadius: 6 },
  energyPercent: { color: '#E8E0F0', fontSize: 13, fontWeight: '600', textAlign: 'center' },
  energyMessage: { color: '#6B5B8A', fontSize: 11, textAlign: 'center', marginTop: 4 },
  watchAdForEnergy: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, marginTop: SPACE.sm, paddingVertical: 8, backgroundColor: 'rgba(245,158,11,0.1)', borderRadius: RADIUS.sm },
  watchAdForEnergyText: { color: '#F59E0B', fontSize: 12, fontWeight: '600' },
  // Balance
  balanceCard: { backgroundColor: 'rgba(245,158,11,0.08)', borderRadius: RADIUS.card, borderWidth: 1, borderColor: '#F59E0B40', padding: SPACE.md, width: '100%', alignItems: 'center', marginTop: SPACE.sm },
  balanceRow: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm },
  balanceValue: { color: '#F59E0B', fontSize: 28, fontWeight: '800' },
  balanceLabel: { color: '#F59E0B', fontSize: 16, fontWeight: '600' },
  balanceSub: { color: '#6B5B8A', fontSize: 11, marginTop: 4 },
  restoreBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 8, paddingHorizontal: 16, borderRadius: RADIUS.sm, backgroundColor: '#A855F710', marginTop: SPACE.sm },
  restoreText: { color: '#A855F7', fontSize: 13, fontWeight: '600' },
  // Ad
  adCard: { backgroundColor: 'rgba(245,158,11,0.08)', borderRadius: RADIUS.card, borderWidth: 1, borderColor: '#F59E0B40', padding: SPACE.md, marginBottom: SPACE.md },
  adHeader: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, marginBottom: SPACE.sm },
  adTitle: { color: '#F59E0B', fontSize: 15, fontWeight: '700' },
  adDesc: { color: '#E8E0F0', fontSize: 13, marginBottom: 6, lineHeight: 20 },
  adRemaining: { color: '#6B5B8A', fontSize: 11, marginBottom: SPACE.sm },
  adWatchBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#F59E0B', paddingVertical: 10, borderRadius: RADIUS.sm },
  adWatchText: { color: '#FFF', fontWeight: '700', fontSize: 14 },
  // Daily
  dailyLoginBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: SPACE.sm, backgroundColor: 'rgba(16,185,129,0.08)', borderRadius: RADIUS.sm, padding: SPACE.md, marginBottom: SPACE.md },
  dailyLoginText: { color: '#10B981', fontSize: 14, fontWeight: '600' },
  // Plans
  billingNotice: { width: '100%', marginHorizontal: SPACE.md, padding: SPACE.md, borderRadius: RADIUS.card, borderWidth: 1, borderColor: '#F59E0B55', backgroundColor: 'rgba(245,158,11,0.08)' },
  billingNoticeText: { color: '#F6C66A', fontSize: 12, textAlign: 'center', lineHeight: 18 },
  planCard: { backgroundColor: 'rgba(26,18,38,0.9)', borderRadius: RADIUS.card, borderWidth: 1, padding: SPACE.md, marginBottom: SPACE.md, position: 'relative' },
  badge: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 4, paddingHorizontal: 9, paddingVertical: 4, borderRadius: 8, marginBottom: 10 },
  badgeText: { color: '#FFF', fontSize: 11, fontWeight: '700' },
  planName: { fontSize: 20, fontWeight: '800', marginBottom: 4 },
  planTagline: { color: '#6B5B8A', fontSize: 12, marginBottom: SPACE.sm },
  priceRow: { flexDirection: 'row', alignItems: 'baseline', gap: 4 },
  price: { color: '#E8E0F0', fontSize: 30, fontWeight: '800' },
  period: { color: '#6B5B8A', fontSize: 13 },
  billingNote: { color: '#10B981', fontSize: 11, marginTop: 4 },
  layersRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginVertical: SPACE.sm },
  layersText: { color: '#A78BFA', fontSize: 12, fontWeight: '600' },
  featuresList: { marginBottom: SPACE.sm, gap: 6 },
  featureRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  featureText: { color: '#E8E0F0', fontSize: 13 },
  subscribeBtn: { paddingVertical: 14, borderRadius: RADIUS.sm, alignItems: 'center' },
  subscribeText: { color: '#FFF', fontWeight: '700', fontSize: 15 },
});
