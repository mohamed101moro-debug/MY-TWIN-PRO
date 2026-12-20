import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, Switch, StyleSheet, Alert } from 'react-native';
import { useTwinCoreStore } from '../../../store/useTwinCoreStore';
import { useAppTheme } from '../../../engine/colors';
import { useRTL } from '../../../lib/useRTL';
import { SPACE, RADIUS } from '../../../src/design/tokens/spacing';
import { apiGet, apiPut } from '../../../lib/httpClient';
import { Globe, Moon, Volume2, Database, Shield, Bell } from 'lucide-react-native';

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
    return () => { mounted = false; };
  }, [setNotificationsEnabled]);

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
