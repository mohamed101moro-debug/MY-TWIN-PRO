import React, { useState, useEffect } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ScrollView } from 'react-native';
import Animated, { FadeIn, FadeOut } from 'react-native-reanimated';
import { EventBus } from '../core/EventBus';
import { unifiedBrainBridge } from '../core/UnifiedBrainBridge';
import { capabilityResolver } from '../coordinators/CapabilityResolver';
import { economyEngine } from '../services/EconomyEngine';
import { apiGet, apiPost } from '../../lib/httpClient';
import { useTwinStore } from '../../store/useTwinStore';
import { useRTL } from '../../lib/useRTL';
import { useAppTheme } from '../../engine/colors';
import { SPACE, RADIUS } from '../../src/design/tokens/spacing';
import { Moon, Compass, TrendingUp, Search, Clock, GitBranch, Sparkles, ChevronRight, Brain } from 'lucide-react-native';

interface DreamSession {
  id: string;
  title: string;
  type: string;
  content: string;
  timestamp: string;
}

const DREAM_ACTIONS = [
  { type: 'interpret', icon: Moon, color: '#8B5CF6', label_ar: 'فسر حلمي', label_en: 'Interpret Dream' },
  { type: 'dna', icon: Compass, color: '#6366F1', label_ar: 'بصمتي الحلمية', label_en: 'Dream DNA' },
  { type: 'patterns', icon: TrendingUp, color: '#A855F7', label_ar: 'أنماط متكررة', label_en: 'Recurring Patterns' },
  { type: 'symbols', icon: Search, color: '#EC4899', label_ar: 'بحث عن رمز', label_en: 'Search Symbol' },
  { type: 'forecast', icon: Sparkles, color: '#F59E0B', label_ar: 'توقعات', label_en: 'Forecast' },
];

export default function DreamCapability() {
  const rtl = useRTL();
  const { colors } = useAppTheme();
  const userId = useTwinStore(state => state.userId) || '';
  const [active, setActive] = useState(false);
  const [inputText, setInputText] = useState('');
  const [activeAction, setActiveAction] = useState<string | null>(null);
  const [sessions, setSessions] = useState<DreamSession[]>([]);
  const [lastDream, setLastDream] = useState<string>('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [lastResponse, setLastResponse] = useState('');
  const [dreamCount, setDreamCount] = useState(0);

  useEffect(() => {
    const unsub1 = EventBus.on('CAPABILITY_ACTIVATED', (payload: any) => { if (payload?.capability === 'dream') { setActive(true); loadDreamContext(); } });
    const unsub2 = EventBus.on('CAPABILITY_DEACTIVATED', () => setActive(false));
    const unsub3 = EventBus.on('WORKSPACE_CHANGE_REQUESTED', (payload: any) => { if (payload?.workspace === 'dream') { setActive(true); loadDreamContext(); } else if (payload?.workspace === null && active) setActive(false); });
    return () => { unsub1(); unsub2(); unsub3(); };
  }, [active]);

  const loadDreamContext = async () => {
    try {
      const saved = await unifiedBrainBridge.getCapabilityMemory('dream', 5);
      if (saved.length > 0) {
        setSessions(saved.map((m: any) => ({ id: m.id, title: (m.expressed_text || m.content || '').substring(0, 60), type: 'dream', content: m.expressed_text || m.content, timestamp: m.created_at || m.timestamp })));
        setLastDream((saved[0].expressed_text || saved[0].content || '').substring(0, 80));
        setDreamCount(saved.length);
      }
    } catch (e) {}
  };

  const handleQuickAction = async (actionType: string) => {
    if ((['interpret', 'symbols'].includes(actionType) && !inputText.trim()) || isProcessing || !userId) return;
    setActiveAction(actionType);
    setIsProcessing(true);
    setLastResponse('');
    try {
      const lang = rtl.isRTL ? 'ar' : 'en';
      const value = inputText.trim() || actionType;
      let result: any;
      if (actionType === 'interpret') {
        result = await apiPost('/api/dreams/interpret', { user_id: userId, dream_text: value, lang }, 60000);
      } else if (actionType === 'dna') {
        result = await apiGet(`/api/dreams/dna/${encodeURIComponent(userId)}?lang=${lang}`);
      } else if (actionType === 'patterns') {
        result = await apiGet(`/api/dreams/patterns/${encodeURIComponent(userId)}?lang=${lang}`);
      } else if (actionType === 'symbols') {
        result = await apiGet(`/api/dreams/symbols?query=${encodeURIComponent(value)}&lang=${lang}`);
      } else if (actionType === 'forecast') {
        result = await apiGet(`/api/dreams/forecast/${encodeURIComponent(userId)}?lang=${lang}`);
      } else {
        throw new Error('Unsupported dream action');
      }
      if (result?.error || result?.status === 'failed') throw new Error(String(result?.error || result?.message || 'Dream request failed'));
      const data = result?.data ?? result;
      const reply = typeof data === 'string' ? data : data?.reply || data?.interpretation || data?.summary || data?.message || JSON.stringify(data);
      const newSession: DreamSession = { id: Date.now().toString(), title: value.substring(0, 60), type: actionType, content: reply, timestamp: new Date().toISOString() };
      setSessions(prev => [newSession, ...prev.slice(0, 9)]);
      setLastResponse(reply);
      if (actionType === 'interpret') setDreamCount(prev => prev + 1);
      try { await unifiedBrainBridge.storeMemory('dream', value, 70, 'curious', ['dream', actionType]); } catch {}
      if (actionType === 'interpret') economyEngine.rewardDream();
    } catch (error) {
      setLastResponse(error instanceof Error ? error.message : (rtl.isRTL ? 'تعذر تحليل الحلم.' : 'Dream request failed.'));
    } finally {
      setIsProcessing(false);
      setInputText('');
    }
  };

  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(async () => {
      try {
        const twinState = await unifiedBrainBridge.getTwinState();
        const emotion = twinState?.twin_emotional_state?.current_emotion || 'neutral';
        if (emotion === 'curious' || emotion === 'focused') {
          EventBus.emit('TWIN_SPEAK', { phrase: rtl.isRTL ? 'هل حلمت الليلة؟' : 'Did you dream tonight?', tone: 'gentle' });
        }
      } catch (e) {}
    }, 8000);
    return () => clearTimeout(timer);
  }, [active]);

  const handleDeactivate = () => {
    EventBus.emit('CAPABILITY_DEACTIVATED', { capability: 'dream', timestamp: Date.now() });
    capabilityResolver.deactivate();
  };

  if (!active) return null;

  return (
    <Animated.View entering={FadeIn.duration(400)} exiting={FadeOut.duration(300)} style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <View style={[styles.iconWrapLarge, { backgroundColor: '#8B5CF6' + '20' }]}>
            <Moon size={24} stroke="#8B5CF6" />
          </View>
          <View>
            <Text style={[styles.headerTitle, { color: colors.text }]}>Dream World</Text>
            <Text style={[styles.headerSubtitle, { color: colors.textSecondary }]}>{rtl.isRTL ? 'عالم الأحلام' : 'Dream World'}</Text>
          </View>
        </View>
        <TouchableOpacity style={styles.closeBtn} onPress={handleDeactivate}>
          <Text style={[styles.closeText, { color: colors.textSecondary }]}>✕</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.scroll} showsVerticalScrollIndicator={false}>
        <View style={[styles.canvasCard, { backgroundColor: colors.card, borderColor: '#8B5CF6' + '40' }]}>
          <View style={styles.canvasHeader}>
            <Moon size={16} stroke="#8B5CF6" />
            <Text style={[styles.canvasLabel, { color: '#8B5CF6' }]}>{rtl.isRTL ? 'احكِ لي حلمك...' : 'Tell me your dream...'}</Text>
          </View>
          <TextInput
            style={[styles.canvasInput, { textAlign: rtl.textAlign, backgroundColor: colors.inputBg, borderColor: colors.border, color: colors.text }]}
            value={inputText}
            onChangeText={setInputText}
            placeholder={rtl.isRTL ? 'احكِ لي ما رأيته الليلة...' : 'Tell me what you saw tonight...'}
            placeholderTextColor={colors.textSecondary}
            multiline
            numberOfLines={4}
            textAlignVertical="top"
          />

          {lastDream && (
            <View style={[styles.lastDreamCard, { backgroundColor: '#8B5CF6' + '10' }]}>
              <Brain size={16} stroke="#8B5CF6" />
              <Text style={[styles.lastDreamText, { color: '#8B5CF6' }]}>{rtl.isRTL ? 'آخر حلم:' : 'Last dream:'} {lastDream}</Text>
            </View>
          )}

          {dreamCount > 0 && (
            <View style={styles.statsRow}>
              <Text style={[styles.statText, { color: colors.textSecondary }]}>{dreamCount} {rtl.isRTL ? 'حلم' : 'dreams'}</Text>
            </View>
          )}

          <View style={styles.actionsGrid}>
            {DREAM_ACTIONS.map(action => {
              const IconComponent = action.icon;
              return (
                <TouchableOpacity
                  key={action.type}
                  style={[styles.actionBtn, { borderColor: action.color + '40' }, activeAction === action.type && { backgroundColor: action.color + '15' }]}
                  onPress={() => handleQuickAction(action.type)}
                  disabled={isProcessing}
                >
                  <IconComponent size={16} stroke={action.color} />
                  <Text style={[styles.actionLabel, { color: action.color }]}>{rtl.isRTL ? action.label_ar : action.label_en}</Text>
                </TouchableOpacity>
              );
            })}
          </View>

          {isProcessing && <Text style={[styles.processingText, { color: '#8B5CF6' }]}>{rtl.isRTL ? 'جاري التحليل...' : 'Analyzing...'}</Text>}

          {lastResponse !== '' && (
            <View style={[styles.responseCard, { backgroundColor: colors.inputBg, borderColor: colors.border }]}>
              <Text style={[styles.responseText, { color: colors.text }]} numberOfLines={10}>{lastResponse}</Text>
            </View>
          )}
        </View>

        {sessions.length > 0 && (
          <View style={styles.sessionsSection}>
            <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>{rtl.isRTL ? 'سجل الأحلام' : 'Dream History'}</Text>
            {sessions.slice(0, 5).map(session => (
              <View key={session.id} style={[styles.sessionItem, { backgroundColor: colors.card }]}>
                <View style={[styles.sessionIcon, { backgroundColor: '#8B5CF6' + '20' }]}>
                  <Moon size={14} stroke="#8B5CF6" />
                </View>
                <View style={styles.sessionInfo}>
                  <Text style={[styles.sessionTitle, { color: colors.text }]} numberOfLines={1}>{session.title}</Text>
                  <Text style={[styles.sessionTime, { color: colors.textSecondary }]}>{new Date(session.timestamp).toLocaleDateString(rtl.isRTL ? 'ar' : 'en')}</Text>
                </View>
              </View>
            ))}
          </View>
        )}
      </ScrollView>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  container: { paddingHorizontal: SPACE.lg, paddingVertical: SPACE.md, maxHeight: '75%' },
  scroll: { gap: SPACE.md },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: SPACE.md },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm },
  iconWrapLarge: { width: 48, height: 48, borderRadius: RADIUS.sm, justifyContent: 'center', alignItems: 'center' },
  headerTitle: { fontSize: 20, fontWeight: '700' },
  headerSubtitle: { fontSize: 12 },
  closeBtn: { padding: 8, borderRadius: RADIUS.sm, backgroundColor: 'rgba(255,255,255,0.05)' },
  closeText: { fontSize: 16, fontWeight: '700' },
  canvasCard: { borderRadius: RADIUS.card, borderWidth: 1, padding: SPACE.md },
  canvasHeader: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, marginBottom: SPACE.sm },
  canvasLabel: { fontSize: 14, fontWeight: '600' },
  canvasInput: { borderRadius: RADIUS.sm, padding: 14, fontSize: 15, borderWidth: 1, minHeight: 100 },
  lastDreamCard: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, borderRadius: RADIUS.sm, padding: SPACE.sm, marginTop: SPACE.sm },
  lastDreamText: { fontSize: 13, flex: 1 },
  statsRow: { marginTop: SPACE.sm, alignItems: 'center' },
  statText: { fontSize: 12 },
  actionsGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm, marginTop: SPACE.md },
  actionBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 14, paddingVertical: 10, borderRadius: RADIUS.sm, borderWidth: 1.5 },
  actionLabel: { fontSize: 13, fontWeight: '600' },
  processingText: { fontSize: 13, marginTop: SPACE.sm, fontStyle: 'italic' },
  responseCard: { borderRadius: RADIUS.sm, padding: SPACE.md, marginTop: SPACE.md, borderWidth: 1 },
  responseText: { fontSize: 14, lineHeight: 22 },
  sessionsSection: { marginTop: SPACE.md },
  sectionTitle: { fontSize: 14, fontWeight: '600', marginBottom: SPACE.sm },
  sessionItem: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, borderRadius: RADIUS.sm, padding: SPACE.sm, marginBottom: 6 },
  sessionIcon: { width: 32, height: 32, borderRadius: 8, justifyContent: 'center', alignItems: 'center' },
  sessionInfo: { flex: 1 },
  sessionTitle: { fontSize: 13, fontWeight: '500' },
  sessionTime: { fontSize: 10 },
});
