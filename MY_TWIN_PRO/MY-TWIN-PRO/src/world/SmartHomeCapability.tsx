import React, { useState, useEffect, useRef } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ScrollView } from 'react-native';
import Animated, { FadeIn, FadeOut } from 'react-native-reanimated';
import { EventBus } from '../core/EventBus';
import { unifiedBrainBridge } from '../core/UnifiedBrainBridge';
import { capabilityResolver } from '../coordinators/CapabilityResolver';
import { apiGet, apiPost } from '../../lib/httpClient';
import { useTwinStore } from '../../store/useTwinStore';
import { useRTL } from '../../lib/useRTL';
import { useAppTheme } from '../../engine/colors';
import { SPACE, RADIUS } from '../../src/design/tokens/spacing';
import { Home, Lightbulb, Thermometer, Music, Wifi, Power, Sparkles, Brain, Clock } from 'lucide-react-native';

interface SmartHomeDevice { entity_id: string; name: string; domain: string; state: string; area_id?: string; }

interface SmartHomeSession {
  id: string;
  title: string;
  type: string;
  content: string;
  timestamp: string;
}

const HOME_ACTIONS = [
  { type: 'command', icon: Power, color: '#10B981', label_ar: 'تحليل أمر', label_en: 'Analyze command' },
  { type: 'status', icon: Home, color: '#3B82F6', label_ar: 'الحالة', label_en: 'Status' },
  { type: 'environment', icon: Thermometer, color: '#F59E0B', label_ar: 'البيئة', label_en: 'Environment' },
  { type: 'automation', icon: Sparkles, color: '#A855F7', label_ar: 'أتمتة', label_en: 'Automation' },
  { type: 'predictions', icon: Brain, color: '#EC4899', label_ar: 'توقعات', label_en: 'Predictions' },
];

export default function SmartHomeCapability() {
  const rtl = useRTL();
  const { colors } = useAppTheme();
  const userId = useTwinStore(state => state.userId) || '';
  const [active, setActive] = useState(false);
  const [inputText, setInputText] = useState('');
  const [activeAction, setActiveAction] = useState<string | null>(null);
  const [sessions, setSessions] = useState<SmartHomeSession[]>([]);
  const [lastCommand, setLastCommand] = useState<string>('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [lastResponse, setLastResponse] = useState('');
  const [devices, setDevices] = useState<SmartHomeDevice[]>([]);
  const [deviceConnection, setDeviceConnection] = useState<any>(null);
  const [pendingDeviceApproval, setPendingDeviceApproval] = useState<{ id: string; summary: string; entity_id: string; service: string } | null>(null);
  const [deviceActionBusy, setDeviceActionBusy] = useState(false);
  const [deviceLoading, setDeviceLoading] = useState(false);
  const [deviceError, setDeviceError] = useState('');
  const loadSequence = useRef(0);

  useEffect(() => {
    const unsub1 = EventBus.on('CAPABILITY_ACTIVATED', (payload: any) => { if (payload?.capability === 'smart_home') { setActive(true); loadHomeContext(); } });
    const unsub2 = EventBus.on('CAPABILITY_DEACTIVATED', () => setActive(false));
    const unsub3 = EventBus.on('WORKSPACE_CHANGE_REQUESTED', (payload: any) => { if (payload?.workspace === 'smart_home') { setActive(true); loadHomeContext(); } else if (payload?.workspace === null && active) setActive(false); });
    return () => { unsub1(); unsub2(); unsub3(); };
  }, [active, userId]);

  useEffect(() => {
    loadSequence.current += 1;
    setSessions([]);
    setDevices([]);
    setDeviceConnection(null);
    setDeviceError('');
    setDeviceLoading(false);
    setPendingDeviceApproval(null);
    setLastCommand('');
    setLastResponse('');
    setInputText('');
    if (active && userId) void loadHomeContext();
  }, [userId]);

  const loadHomeContext = async () => {
    const sequence = ++loadSequence.current;
    const requestUserId = userId;
    setDeviceLoading(true);
    setDeviceError('');
    try {
      const saved = await unifiedBrainBridge.getCapabilityMemory('smart_home', 5);
      if (sequence !== loadSequence.current) return;
      if (saved.length > 0) {
        setSessions(saved.map((m: any) => ({ id: m.id, title: (m.expressed_text || m.content || '').substring(0, 60), type: m.relatedTo?.[0] || 'command', content: m.expressed_text || m.content, timestamp: m.created_at || m.timestamp })));
        setLastCommand((saved[0].expressed_text || saved[0].content || '').substring(0, 80));
      } else {
        setSessions([]);
        setLastCommand('');
      }
    } catch (e) {
      // Memory history is optional; device discovery must remain available.
    }
    if (!requestUserId) {
      if (sequence === loadSequence.current) {
        setDevices([]);
        setDeviceConnection(null);
        setDeviceLoading(false);
      }
      return;
    }
    try {
      const approvalsResponse: any = await apiGet('/api/agent/approvals');
      if (sequence !== loadSequence.current) return;
      const approvalsData = approvalsResponse?.data ?? approvalsResponse;
      const pending = Array.isArray(approvalsData?.approvals)
        ? approvalsData.approvals.find((item: any) => item?.tool_name === 'device_control')
        : null;
      setPendingDeviceApproval(pending ? {
        id: String(pending.id),
        summary: String(pending.summary || 'Device action awaiting approval'),
        entity_id: '',
        service: '',
      } : null);
    } catch {
      // Device discovery remains independent if the approval inbox is unavailable.
    }
    if (sequence !== loadSequence.current) return;
    try {
      const response: any = await apiGet('/api/smart-home/devices');
      if (sequence !== loadSequence.current) return;
      const data = response?.data ?? response;
      setDevices(Array.isArray(data?.devices) ? data.devices : []);
      setDeviceConnection(data?.connection || null);
    } catch (e: any) {
      if (sequence !== loadSequence.current) return;
      setDevices([]);
      setDeviceConnection({ connected: false, mode: 'unavailable' });
      setDeviceError(String(e?.message || 'DEVICE_DISCOVERY_FAILED'));
    } finally {
      if (sequence === loadSequence.current) setDeviceLoading(false);
    }
  };

  const getDeviceActions = (domain: string) => {
    const actions: Record<string, { service: string; label_ar: string; label_en: string }[]> = {
      light: [{ service: 'light.turn_on', label_ar: 'تشغيل', label_en: 'On' }, { service: 'light.turn_off', label_ar: 'إيقاف', label_en: 'Off' }],
      switch: [{ service: 'switch.turn_on', label_ar: 'تشغيل', label_en: 'On' }, { service: 'switch.turn_off', label_ar: 'إيقاف', label_en: 'Off' }],
      fan: [{ service: 'fan.turn_on', label_ar: 'تشغيل', label_en: 'On' }, { service: 'fan.turn_off', label_ar: 'إيقاف', label_en: 'Off' }],
      climate: [{ service: 'climate.turn_on', label_ar: 'تشغيل', label_en: 'On' }, { service: 'climate.turn_off', label_ar: 'إيقاف', label_en: 'Off' }],
      cover: [{ service: 'cover.open_cover', label_ar: 'فتح', label_en: 'Open' }, { service: 'cover.close_cover', label_ar: 'إغلاق', label_en: 'Close' }],
      lock: [{ service: 'lock.lock', label_ar: 'قفل', label_en: 'Lock' }, { service: 'lock.unlock', label_ar: 'فتح القفل', label_en: 'Unlock' }],
      media_player: [{ service: 'media_player.media_play', label_ar: 'تشغيل', label_en: 'Play' }, { service: 'media_player.media_pause', label_ar: 'إيقاف مؤقت', label_en: 'Pause' }],
    };
    return actions[domain] || [];
  };

  const requestDeviceAction = async (device: SmartHomeDevice, service: string) => {
    if (!userId || deviceActionBusy || pendingDeviceApproval) return;
    setDeviceActionBusy(true);
    try {
      const response: any = await apiPost('/api/smart-home/device-action', {
        entity_id: device.entity_id,
        service,
        data: {},
      }, 30000);
      const data = response?.data ?? response;
      if (data?.status !== 'approval_required' || !data?.approval_id) {
        throw new Error(data?.reason || 'DEVICE_ACTION_NOT_QUEUED');
      }
      setPendingDeviceApproval({
        id: data.approval_id,
        summary: data.summary || service,
        entity_id: device.entity_id,
        service,
      });
      setLastResponse(rtl.isRTL
        ? 'تم تجهيز طلب التحكم. لم يتم تنفيذ أي أمر بعد؛ يلزم اعتمادك الصريح.'
        : 'The device action is queued. Nothing has been executed; your explicit approval is required.');
    } catch (error: any) {
      setLastResponse(error?.message || (rtl.isRTL ? 'تعذر تجهيز طلب التحكم.' : 'Could not queue device action.'));
    } finally {
      setDeviceActionBusy(false);
    }
  };

  const approveDeviceAction = async () => {
    if (!pendingDeviceApproval || deviceActionBusy) return;
    setDeviceActionBusy(true);
    try {
      const response: any = await apiPost(
        '/api/agent/approvals/' + encodeURIComponent(pendingDeviceApproval.id) + '/approve',
        {},
        40000,
      );
      const data = response?.data ?? response;
      if (data?.status !== 'executed' || data?.result?.status !== 'verified') {
        throw new Error(data?.reason || data?.status || 'DEVICE_ACTION_NOT_VERIFIED');
      }
      setLastResponse(rtl.isRTL
        ? 'تم تنفيذ الأمر والتحقق من حالة الجهاز: ' + data.result.state
        : 'Action executed and device state verified: ' + data.result.state);
      setPendingDeviceApproval(null);
      await loadHomeContext();
    } catch (error: any) {
      const message = String(error?.message || '');
      if (message.includes('executed_audit_pending') || message.includes('approval_audit_pending_no_retry')) {
        setLastResponse(rtl.isRTL
          ? 'قد يكون الأمر وصل للجهاز، لكن تعذر تأكيد سجل التنفيذ. لا تعاود الإرسال قبل فحص حالة الجهاز.'
          : 'The command may have reached the device, but audit confirmation failed. Do not retry until you inspect the device state.');
      } else {
        setLastResponse(error?.message || (rtl.isRTL ? 'فشل التنفيذ أو التحقق من الجهاز.' : 'Device execution or state verification failed.'));
        try {
          const statusResponse: any = await apiGet(
            '/api/agent/approvals/' + encodeURIComponent(pendingDeviceApproval.id),
          );
          const statusData = statusResponse?.data ?? statusResponse;
          if (statusData?.status !== 'pending') setPendingDeviceApproval(null);
        } catch {
          // Keep the approval visible; the user must inspect status before retrying.
        }
      }
    } finally {
      setDeviceActionBusy(false);
    }
  };

  const denyDeviceAction = async () => {
    if (!pendingDeviceApproval || deviceActionBusy) return;
    setDeviceActionBusy(true);
    let denied = false;
    try {
      await apiPost('/api/agent/approvals/' + encodeURIComponent(pendingDeviceApproval.id) + '/deny', {}, 15000);
      denied = true;
      setLastResponse(rtl.isRTL ? 'تم رفض طلب التحكم. لم يتم تنفيذ الأمر.' : 'Action denied. No device command was executed.');
    } catch (error: any) {
      setLastResponse(error?.message || 'Could not deny approval. Refresh the approval status before retrying.');
    } finally {
      if (denied) setPendingDeviceApproval(null);
      setDeviceActionBusy(false);
    }
  };

  const handleQuickAction = async (actionType: string) => {
    if ((actionType === 'command' && !inputText.trim()) || isProcessing || !userId) return;
    setActiveAction(actionType);
    setIsProcessing(true);
    setLastResponse('');
    try {
      const lang = rtl.isRTL ? 'ar' : 'en';
      let result: any;
      if (actionType === 'command') {
        result = await apiPost('/api/smart-home/command', { user_id: userId, command: inputText.trim(), lang }, 60000);
      } else if (actionType === 'status') {
        result = await apiGet(`/api/smart-home/status?user_id=${encodeURIComponent(userId)}`);
      } else if (actionType === 'environment') {
        result = await apiGet(`/api/smart-home/environment/${encodeURIComponent(userId)}?lang=${lang}`);
      } else if (actionType === 'automation') {
        result = await apiPost(`/api/smart-home/automation/suggest?user_id=${encodeURIComponent(userId)}&lang=${lang}`, {}, 60000);
      } else if (actionType === 'predictions') {
        result = await apiGet(`/api/smart-home/predictions/${encodeURIComponent(userId)}`);
      } else {
        throw new Error('Unsupported smart-home action');
      }
      if (result?.error || result?.status === 'failed') throw new Error(String(result?.error || result?.message || 'Smart-home request failed'));
      const data = result?.data ?? result;
      const replyText = typeof data === 'string' ? data : data?.reply || data?.summary || data?.message || JSON.stringify(data);
      const proposalOnly = actionType === 'command' && data?.execution_status === 'proposal_only';
      const reply = proposalOnly
        ? `${replyText}\n\n${rtl.isRTL ? 'اقتراح فقط: لم يتم إرسال أمر إلى أي جهاز. يتطلب التنفيذ ربط جهاز عبر بوابة التنفيذ وموافقة المستخدم.' : 'Proposal only: no device command was sent. Execution requires a connected device through the Execution Gateway and user approval.'}`
        : replyText;
      const title = inputText.trim() || actionType;
      const newSession: SmartHomeSession = { id: Date.now().toString(), title: title.substring(0, 60), type: actionType, content: reply, timestamp: new Date().toISOString() };
      setSessions(prev => [newSession, ...prev.slice(0, 9)]);
      setLastResponse(reply);
      if (actionType === 'command') {
        setLastCommand(inputText.trim());
        try { await unifiedBrainBridge.storeMemory('observation', inputText.trim(), 50, 'neutral', ['smart_home', 'requested_command']); } catch {}
      }
    } catch (error) {
      setLastResponse(error instanceof Error ? error.message : (rtl.isRTL ? 'تعذر تحليل طلب المنزل الذكي.' : 'Smart-home request could not be analyzed.'));
    } finally {
      setIsProcessing(false);
      if (actionType === 'command') setInputText('');
    }
  };

  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(async () => {
      try {
        const twinState = await unifiedBrainBridge.getTwinState();
        const emotion = twinState?.twin_emotional_state?.current_emotion || 'neutral';
        if (emotion === 'neutral' || emotion === 'focused') {
          EventBus.emit('TWIN_SPEAK', { phrase: rtl.isRTL ? 'هل تحتاج شيئاً في المنزل؟' : 'Do you need anything at home?', tone: 'gentle' });
        }
      } catch (e) {}
    }, 8000);
    return () => clearTimeout(timer);
  }, [active]);

  const handleDeactivate = () => {
    EventBus.emit('CAPABILITY_DEACTIVATED', { capability: 'smart_home', timestamp: Date.now() });
    capabilityResolver.deactivate();
  };

  if (!active) return null;

  return (
    <Animated.View entering={FadeIn.duration(400)} exiting={FadeOut.duration(300)} style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <View style={[styles.iconWrapLarge, { backgroundColor: colors.success + '20' }]}>
            <Home size={24} stroke={colors.success} />
          </View>
          <View>
            <Text style={[styles.headerTitle, { color: colors.text }]}>Smart Home</Text>
            <Text style={[styles.headerSubtitle, { color: colors.textSecondary }]}>{rtl.isRTL ? 'المنزل الذكي' : 'Smart Home'}</Text>
          </View>
        </View>
        <TouchableOpacity style={styles.closeBtn} onPress={handleDeactivate}>
          <Text style={[styles.closeText, { color: colors.textSecondary }]}>✕</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.scroll} showsVerticalScrollIndicator={false}>
        {lastCommand && (
          <View style={[styles.lastCommandCard, { backgroundColor: colors.success + '10' }]}>
            <Brain size={16} stroke={colors.success} />
            <Text style={[styles.lastCommandText, { color: colors.success }]}>{rtl.isRTL ? 'آخر طلب:' : 'Last request:'} {lastCommand}</Text>
          </View>
        )}

        <View style={[styles.canvasCard, { backgroundColor: colors.card, borderColor: colors.success + '40' }]}>
          <View style={styles.canvasHeader}>
            <Power size={16} stroke={colors.success} />
            <Text style={[styles.canvasLabel, { color: colors.success }]}>{rtl.isRTL ? 'ما الأمر الذي تريد تحليله لمنزلك؟' : 'What home request would you like to analyze?'}</Text>
          </View>
          <TextInput
            style={[styles.canvasInput, { textAlign: rtl.textAlign, backgroundColor: colors.inputBg, borderColor: colors.border, color: colors.text }]}
            value={inputText}
            onChangeText={setInputText}
            placeholder={rtl.isRTL ? 'مثلاً: اقترح ضبط الإضاءة أو درجة الحرارة...' : 'e.g., Suggest lighting or temperature settings...'}
            placeholderTextColor={colors.textSecondary}
            multiline
            numberOfLines={3}
            textAlignVertical="top"
          />

          <View style={styles.actionsGrid}>
            {HOME_ACTIONS.map(action => {
              const Icon = action.icon;
              return (
                <TouchableOpacity
                  key={action.type}
                  style={[styles.actionBtn, { borderColor: action.color + '40' }, activeAction === action.type && { backgroundColor: action.color + '15' }]}
                  onPress={() => handleQuickAction(action.type)}
                  disabled={isProcessing}
                >
                  <Icon size={16} stroke={action.color} />
                  <Text style={[styles.actionLabel, { color: action.color }]}>{rtl.isRTL ? action.label_ar : action.label_en}</Text>
                </TouchableOpacity>
              );
            })}
          </View>

          {isProcessing && <Text style={[styles.processingText, { color: colors.success }]}>{rtl.isRTL ? 'جاري تحليل الطلب...' : 'Analyzing request...'}</Text>}

          {lastResponse !== '' && (
            <View style={[styles.responseCard, { backgroundColor: colors.inputBg, borderColor: colors.border }]}>
              <Text style={[styles.responseText, { color: colors.text }]} numberOfLines={10}>{lastResponse}</Text>
            </View>
          )}
        </View>

        <View style={[styles.canvasCard, { backgroundColor: colors.card, borderColor: colors.border, marginTop: SPACE.md }]}>
          <View style={styles.canvasHeader}>
            <Home size={16} stroke={colors.success} />
            <Text style={[styles.canvasLabel, { color: colors.text }]}>
              {rtl.isRTL ? 'الأجهزة المنزلية' : 'Home devices'}
            </Text>
            <TouchableOpacity onPress={loadHomeContext} disabled={deviceActionBusy}>
              <Text style={{ color: colors.success, fontSize: 12 }}>{rtl.isRTL ? 'تحديث' : 'Refresh'}</Text>
            </TouchableOpacity>
          </View>
          <Text style={[styles.sessionTime, { color: colors.textSecondary }]}>
            {deviceLoading
              ? (rtl.isRTL ? 'جارٍ تحميل الأجهزة...' : 'Loading devices...')
              : deviceConnection?.connected
                ? (rtl.isRTL ? 'Home Assistant متصل' : 'Home Assistant connected')
                : (rtl.isRTL ? 'التحكم المادي غير مهيأ أو غير متصل' : 'Physical control is not configured or connected')}
          </Text>
          {!!deviceError && (
            <Text style={[styles.sessionTime, { color: colors.textSecondary }]}>{deviceError}</Text>
          )}
          {!deviceLoading && !deviceError && devices.length === 0 && (
            <Text style={[styles.sessionTime, { color: colors.textSecondary }]}>
              {rtl.isRTL ? 'لا توجد أجهزة متاحة لهذا الحساب.' : 'No devices are available for this account.'}
            </Text>
          )}
          {devices.map(device => (
            <View key={device.entity_id} style={[styles.deviceCard, { borderColor: colors.border }]}>
              <View style={{ flex: 1 }}>
                <Text style={[styles.sessionTitle, { color: colors.text }]}>{device.name}</Text>
                <Text style={[styles.sessionTime, { color: colors.textSecondary }]}>{device.entity_id} · {device.state}</Text>
              </View>
              <View style={styles.deviceActions}>
                {getDeviceActions(device.domain).map(action => (
                  <TouchableOpacity
                    key={action.service}
                    style={[styles.deviceActionBtn, { borderColor: colors.success + '70' }]}
                    onPress={() => requestDeviceAction(device, action.service)}
                    disabled={deviceActionBusy || !!pendingDeviceApproval}
                  >
                    <Text style={[styles.deviceActionText, { color: colors.success }]}>
                      {rtl.isRTL ? action.label_ar : action.label_en}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
          ))}
          {pendingDeviceApproval && (
            <View style={[styles.approvalCard, { borderColor: colors.success, backgroundColor: colors.inputBg }]}>
              <Text style={[styles.sessionTitle, { color: colors.text }]}>
                {rtl.isRTL ? 'موافقتك مطلوبة' : 'Your approval is required'}
              </Text>
              {pendingDeviceApproval.entity_id ? (
                <>
                  <Text style={[styles.responseText, { color: colors.text }]}>
                    {rtl.isRTL ? 'الجهاز: ' : 'Device: '}{pendingDeviceApproval.entity_id}
                  </Text>
                  <Text style={[styles.responseText, { color: colors.text }]}>
                    {rtl.isRTL ? 'الأمر: ' : 'Action: '}{pendingDeviceApproval.service}
                  </Text>
                </>
              ) : (
                <Text style={[styles.responseText, { color: colors.text }]}>{pendingDeviceApproval.summary}</Text>
              )}
              <View style={styles.deviceActions}>
                <TouchableOpacity style={[styles.deviceActionBtn, { backgroundColor: colors.success }]} onPress={approveDeviceAction} disabled={deviceActionBusy}>
                  <Text style={styles.approveText}>{rtl.isRTL ? 'موافقة وتنفيذ' : 'Approve & execute'}</Text>
                </TouchableOpacity>
                <TouchableOpacity style={[styles.deviceActionBtn, { borderColor: colors.border }]} onPress={denyDeviceAction} disabled={deviceActionBusy}>
                  <Text style={[styles.deviceActionText, { color: colors.textSecondary }]}>{rtl.isRTL ? 'رفض' : 'Deny'}</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
        </View>

        {sessions.length > 0 && (
          <View style={styles.sessionsSection}>
            <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>{rtl.isRTL ? 'أوامر سابقة' : 'Previous Commands'}</Text>
            {sessions.slice(0, 5).map(session => (
              <View key={session.id} style={[styles.sessionItem, { backgroundColor: colors.card }]}>
                <View style={[styles.sessionIcon, { backgroundColor: colors.success + '20' }]}>
                  <Home size={14} stroke={colors.success} />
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
  lastCommandCard: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, borderRadius: RADIUS.sm, padding: SPACE.sm, marginBottom: SPACE.md },
  lastCommandText: { fontSize: 13, flex: 1 },
  canvasCard: { borderRadius: RADIUS.card, borderWidth: 1, padding: SPACE.md },
  canvasHeader: { flexDirection: 'row', alignItems: 'center', gap: SPACE.sm, marginBottom: SPACE.sm },
  canvasLabel: { fontSize: 14, fontWeight: '600' },
  canvasInput: { borderRadius: RADIUS.sm, padding: 14, fontSize: 15, borderWidth: 1, minHeight: 80 },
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
  deviceCard: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderWidth: 1, borderRadius: RADIUS.sm, padding: SPACE.sm, marginTop: SPACE.sm, gap: SPACE.sm },
  deviceActions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 6 },
  deviceActionBtn: { borderWidth: 1, borderRadius: RADIUS.sm, paddingHorizontal: 10, paddingVertical: 7 },
  deviceActionText: { fontSize: 12, fontWeight: '600' },
  approveText: { fontSize: 12, fontWeight: '700', color: '#FFFFFF' },
  approvalCard: { borderWidth: 1, borderRadius: RADIUS.sm, padding: SPACE.md, marginTop: SPACE.md },
});
