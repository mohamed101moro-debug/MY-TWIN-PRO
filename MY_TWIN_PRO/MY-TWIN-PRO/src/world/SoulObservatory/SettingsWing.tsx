import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, Switch, StyleSheet, Alert, Linking } from 'react-native';
import { useTwinCoreStore } from '../../../store/useTwinCoreStore';
import { useAppTheme } from '../../../engine/colors';
import { useRTL } from '../../../lib/useRTL';
import { SPACE, RADIUS } from '../../../src/design/tokens/spacing';
import { apiGet, apiPost, apiPut } from '../../../lib/httpClient';
import { Globe, Moon, Volume2, Database, Shield, Bell, MessageCircle, RefreshCw } from 'lucide-react-native';

export default function SettingsWing() {
  const rtl = useRTL();
  const { colors } = useAppTheme();
  const {
    calmMode, toggleCalmMode, lang, setLang, theme, toggleTheme,
    voiceEnabled, setVoiceEnabled, notificationsEnabled, setNotificationsEnabled,
    memoryRetentionEnabled, setMemoryRetentionEnabled,
  } = useTwinCoreStore();
  const isDark = theme === 'dark';
  const [proactiveEnabled, setProactiveEnabled] = useState(false);
  const [pushTokenRegistered, setPushTokenRegistered] = useState(false);
  const [pushSettingsLoading, setPushSettingsLoading] = useState(true);
  const [pushSettingsSaving, setPushSettingsSaving] = useState(false);
  const [telegramLinked, setTelegramLinked] = useState(false);
  const [telegramReady, setTelegramReady] = useState(false);
  const [telegramCode, setTelegramCode] = useState('');
  const [telegramBusy, setTelegramBusy] = useState(false);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const response = await apiGet('/api/push/settings');
        const payload = response?.data || response;
        const settings = payload?.settings || {};
        if (!mounted) return;
        setNotificationsEnabled(settings.enabled === true);
        setProactiveEnabled(settings.proactive_enabled === true);
        setPushTokenRegistered(payload?.token_registered === true);
      } catch {
        if (!mounted) return;
        setNotificationsEnabled(false);
        setProactiveEnabled(false);
        setPushTokenRegistered(false);
      } finally {
        if (mounted) setPushSettingsLoading(false);
      }
    })();
    void refreshTelegramStatus();
    return () => { mounted = false; };
  }, [setNotificationsEnabled]);

  const refreshTelegramStatus = async () => {
    try {
      const response = await apiGet('/api/profile/telegram/link-status');
      const payload = response?.data || response;
      setTelegramLinked(payload?.linked === true);
      setTelegramReady(true);
    } catch {
      setTelegramLinked(false);
      setTelegramReady(false);
    }
  };

  const createTelegramLinkCode = async () => {
    if (telegramBusy || telegramLinked || !telegramReady) return;
    setTelegramBusy(true);
    setTelegramCode('');
    try {
      const response = await apiPost('/api/profile/telegram/link-code', {});
      const payload = response?.data || response;
      if (!payload?.code || typeof payload.code !== 'string') {
        throw new Error('تعذر تأكيد إنشاء رمز الربط');
      }
      setTelegramCode(payload.code);
    } catch (error: any) {
      Alert.alert(
        rtl.isRTL ? 'تعذر إنشاء رمز الربط' : 'Could not create link code',
        String(error?.message || ''),
      );
    } finally {
      setTelegramBusy(false);
    }
  };

  const openTelegramBot = async () => {
    try {
      await Linking.openURL('https://t.me/MyTwin_entity_Bot');
    } catch {
      Alert.alert(rtl.isRTL ? 'تعذر فتح Telegram' : 'Could not open Telegram');
    }
  };

  const handleNotificationsChange = async (value: boolean) => {
    const previous = notificationsEnabled;
    setNotificationsEnabled(value);
    setPushSettingsSaving(true);
    try {
      await apiPut('/api/push/settings', { enabled: value });
    } catch {
      setNotificationsEnabled(previous);
      Alert.alert(rtl.isRTL ? 'تعذر حفظ الإعداد' : 'Could not save setting');
    } finally {
      setPushSettingsSaving(false);
    }
  };

  const handleProactiveChange = async (value: boolean) => {
    if (value && (!notificationsEnabled || !pushTokenRegistered)) return;
    const previous = proactiveEnabled;
    setProactiveEnabled(value);
    setPushSettingsSaving(true);
    try {
      await apiPut('/api/push/settings', { proactive_enabled: value });
    } catch {
      setProactiveEnabled(previous);
      Alert.alert(rtl.isRTL ? 'تعذر حفظ الموافقة' : 'Could not save consent');
    } finally {
      setPushSettingsSaving(false);
    }
  };

  return (
    <View style={[styles.container, { backgroundColor: colors.bg }]}>
      <Text style={[styles.title, { color: colors.text }]}>{rtl.isRTL ? 'الإعدادات' : 'Settings'}</Text>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'المظهر' : 'Appearance'}</Text>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <Moon size={18} stroke={colors.accent} />
            <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'الوضع الداكن' : 'Dark Mode'}</Text>
          </View>
          <Switch value={isDark} onValueChange={toggleTheme} trackColor={{ false: colors.border, true: colors.accent + '50' }} thumbColor={isDark ? colors.accent : colors.textSecondary} />
        </View>
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'الصوت' : 'Voice'}</Text>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <Volume2 size={18} stroke={colors.accent} />
            <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'الصوت' : 'Voice'}</Text>
          </View>
          <Switch value={voiceEnabled} onValueChange={setVoiceEnabled} trackColor={{ false: colors.border, true: colors.accent + '50' }} thumbColor={voiceEnabled ? colors.accent : colors.textSecondary} />
        </View>
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'اللغة' : 'Language'}</Text>
        <TouchableOpacity style={[styles.langBtn, { backgroundColor: colors.card }]} onPress={() => setLang(lang === 'ar' ? 'en' : 'ar')}>
          <Globe size={18} stroke={colors.accent} />
          <Text style={[styles.langText, { color: colors.text }]}>{lang === 'ar' ? 'العربية' : 'English'}</Text>
          <Text style={[styles.langSwitch, { color: colors.accent }]}>{rtl.isRTL ? 'تغيير' : 'Switch'}</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'الذاكرة' : 'Memory'}</Text>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <Database size={18} stroke={colors.accent} />
            <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'الاحتفاظ بالذكريات' : 'Memory Retention'}</Text>
          </View>
          <Switch value={memoryRetentionEnabled} onValueChange={setMemoryRetentionEnabled} trackColor={{ false: colors.border, true: colors.accent + '50' }} thumbColor={memoryRetentionEnabled ? colors.accent : colors.textSecondary} />
        </View>
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'الإشعارات' : 'Notifications'}</Text>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <Bell size={18} stroke={colors.accent} />
            <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'الإشعارات العامة' : 'Notifications'}</Text>
          </View>
          <Switch value={notificationsEnabled} onValueChange={handleNotificationsChange} disabled={pushSettingsLoading || pushSettingsSaving} trackColor={{ false: colors.border, true: colors.accent + '50' }} thumbColor={notificationsEnabled ? colors.accent : colors.textSecondary} />
        </View>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <Bell size={18} stroke={colors.accent} />
            <View style={{ flex: 1 }}>
              <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'المبادرات الاستباقية' : 'Proactive check-ins'}</Text>
              <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
                {rtl.isRTL ? 'موافقة منفصلة؛ لا تُرسل دون تفعيلها وتسجيل الجهاز.' : 'Separate opt-in; requires notifications and a registered device.'}
              </Text>
            </View>
          </View>
          <Switch
            value={proactiveEnabled}
            onValueChange={handleProactiveChange}
            disabled={pushSettingsLoading || pushSettingsSaving || (!notificationsEnabled && !proactiveEnabled) || (!pushTokenRegistered && !proactiveEnabled)}
            trackColor={{ false: colors.border, true: colors.accent + '50' }}
            thumbColor={proactiveEnabled ? colors.accent : colors.textSecondary}
          />
        </View>
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'ربط Telegram' : 'Telegram account'}</Text>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <MessageCircle size={18} stroke={colors.accent} />
            <View style={{ flex: 1 }}>
              <Text style={[styles.rowLabel, { color: colors.text }]}>
                {telegramLinked
                  ? (rtl.isRTL ? 'حساب Telegram مرتبط' : 'Telegram account linked')
                  : (rtl.isRTL ? 'الحساب غير مرتبط' : 'Account not linked')}
              </Text>
              <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
                {rtl.isRTL ? 'رمز مؤقت صالح لمدة 10 دقائق، ويُستخدم مرة واحدة.' : 'One-time code, valid for 10 minutes.'}
              </Text>
            </View>
          </View>
          <TouchableOpacity onPress={refreshTelegramStatus} accessibilityRole="button" style={{ padding: 8 }}>
            <RefreshCw size={17} color={colors.accent} />
          </TouchableOpacity>
        </View>
        {!telegramReady ? (
          <Text style={{ color: colors.textSecondary, fontSize: 12, paddingVertical: 8 }}>
            {rtl.isRTL ? 'ربط Telegram غير متاح بعد؛ سيظهر هنا عند تفعيل خدمة الربط.' : 'Telegram linking is not enabled yet. This section will activate when the service is ready.'}
          </Text>
        ) : null}
        {telegramReady && !telegramLinked ? (
          <TouchableOpacity
            onPress={createTelegramLinkCode}
            disabled={telegramBusy}
            style={[styles.langBtn, { backgroundColor: colors.card, opacity: telegramBusy ? 0.55 : 1 }]}
            accessibilityRole="button"
          >
            <Text style={[styles.langText, { color: colors.text }]}>
              {telegramBusy
                ? (rtl.isRTL ? 'جارٍ إنشاء الرمز...' : 'Creating code...')
                : (rtl.isRTL ? 'إنشاء رمز الربط' : 'Generate link code')}
            </Text>
          </TouchableOpacity>
        ) : null}
        {telegramCode ? (
          <View style={[styles.row, { backgroundColor: colors.card, flexDirection: 'column', alignItems: 'stretch' }]}>
            <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'أرسل هذا الأمر إلى البوت:' : 'Send this command to the bot:'}</Text>
            <Text selectable style={{ color: colors.accent, fontSize: 16, fontWeight: '700', textAlign: 'center', paddingVertical: 8 }}>
              /link {telegramCode}
            </Text>
            <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
              {rtl.isRTL ? 'ينتهي الرمز بعد 10 دقائق. لا تشاركه مع أي شخص.' : 'Expires in 10 minutes. Do not share it.'}
            </Text>
            <TouchableOpacity onPress={openTelegramBot} style={[styles.langBtn, { backgroundColor: colors.bg }]} accessibilityRole="button">
              <Text style={[styles.langText, { color: colors.text }]}>{rtl.isRTL ? 'فتح بوت MyTwin' : 'Open MyTwin bot'}</Text>
              <Globe size={17} color={colors.accent} />
            </TouchableOpacity>
          </View>
        ) : null}
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.accent }]}>{rtl.isRTL ? 'الخصوصية' : 'Privacy'}</Text>
        <View style={[styles.row, { backgroundColor: colors.card }]}>
          <View style={styles.rowLeft}>
            <Shield size={18} stroke={colors.accent} />
            <Text style={[styles.rowLabel, { color: colors.text }]}>{rtl.isRTL ? 'وضع الهدوء' : 'Calm Mode'}</Text>
          </View>
          <Switch value={calmMode} onValueChange={toggleCalmMode} trackColor={{ false: colors.border, true: colors.accent + '50' }} thumbColor={calmMode ? colors.accent : colors.textSecondary} />
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: SPACE.lg },
  title: { fontSize: 18, fontWeight: '700', marginBottom: SPACE.sm },
  section: { gap: SPACE.sm },
  sectionTitle: { fontSize: 13, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderRadius: RADIUS.sm, padding: SPACE.md },
  rowLeft: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, flex: 1 },
  rowLabel: { fontSize: 14, fontWeight: '500' },
  langBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderRadius: RADIUS.sm, padding: SPACE.md },
  langText: { fontSize: 14, fontWeight: '500', flex: 1, marginLeft: SPACE.sm },
  langSwitch: { fontSize: 13, fontWeight: '600' },
});
