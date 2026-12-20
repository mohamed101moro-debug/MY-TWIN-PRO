import React, { useEffect, useState, useCallback, useRef } from 'react';
import {
  View, Text, TextInput, StyleSheet, KeyboardAvoidingView,
  Platform, TouchableOpacity, ScrollView, Dimensions, useColorScheme, Alert, Linking,
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Haptics from 'expo-haptics';
import * as FileSystem from 'expo-file-system';
import { apiPost, apiGet } from '../lib/httpClient';
import { fileStorageService } from '../src/services/FileStorageService';
import { economyEngine } from '../src/services/EconomyEngine';
import { getAdUnitId } from '../lib/adConfig';
import { useTwinBrain } from '../src/hooks/useTwinBrain';
import { track } from '../lib/analytics';
import { useRTL } from '../lib/useRTL';
import { useRouter } from 'expo-router';
import { useAppTheme, ThemeColors } from '../engine/colors';
import { useTwinStore } from '../store/useTwinStore';
import { stateBus } from '../src/core/StateBus';
import { presenceBridge } from '../src/core/PresenceBridge';
import { EventBus } from '../src/core/EventBus';
import { devicePresenceEngine } from '../engine/device/DevicePresenceEngine';
import { useVoicePresence } from '../src/hooks/useVoicePresence';
import { twinEyeIntegrationService } from '../src/services/TwinEyeIntegrationService';
import ConsciousBeing from '../src/components/conscious/ConsciousBeing';
import SoulObservatory from '../src/world/SoulObservatory/SoulObservatory';
import StudyCapability from '../src/world/StudyCapability';
import DeveloperLabCapability from '../src/world/DeveloperLabCapability';
import BusinessCapability from '../src/world/BusinessCapability';
import ContentCreatorCapability from '../src/world/ContentCreatorCapability';
import DreamCapability from '../src/world/DreamCapability';
import LifeCoachCapability from '../src/world/LifeCoachCapability';
import TaskManagerCapability from '../src/world/TaskManagerCapability';
import AIImageCapability from '../src/world/AIImageCapability';
import SmartHomeCapability from '../src/world/SmartHomeCapability';
import { Send, Mic, MicOff, Database, Eye, Heart, Sparkles, Target, Moon, X, Camera, FileText, Download, Briefcase } from 'lucide-react-native';

let _voiceEngine: any = null;
const getVoice = () => { if (!_voiceEngine) { try { _voiceEngine = require('../engine/voice/VoiceEngine').voiceEngine; } catch {} } return _voiceEngine; };
const safeShareVision = async (userId: string, lang: string) => { try { return await require('../engine/vision/VisionBridge').shareVision(userId, lang); } catch { return null; } };
const getSharedPlace = (): string => { try { return require('../engine/vision/VisionBridge').sharedPresence?.place || ''; } catch { return ''; } };
const enrich = (text: string): string => { try { return require('../engine/sensor/SensorContextEngine').sensorContextEngine.enrichMessage(text); } catch { return text; } };

const { height } = Dimensions.get('window');
const withTimeout = <T,>(pr: Promise<T>, ms = 20000): Promise<T> => new Promise((resolve, reject) => {
  const timer = setTimeout(() => reject(new Error('timeout')), ms);
  pr.then(value => { clearTimeout(timer); resolve(value); }, error => { clearTimeout(timer); reject(error); });
});
const clamp01 = (n: number) => Math.max(0, Math.min(1, Number.isFinite(n) ? n : 0.5));

const WINGS = [
  { key: 'memory', label: 'الذاكرة', Icon: Database },
  { key: 'perception', label: 'الإدراك', Icon: Eye },
  { key: 'emotion', label: 'المشاعر', Icon: Heart },
  { key: 'intuition', label: 'الحدس', Icon: Sparkles },
  { key: 'goals', label: 'الأهداف', Icon: Target },
  { key: 'dreams', label: 'الأحلام', Icon: Moon },
  { key: 'files', label: 'ملفاتي', Icon: FileText },
];

const emotionHaptic = async (em: string) => {
  try {
    if (em.includes('happ') || em.includes('excit') || em.includes('surpr'))
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
    else if (em.includes('ang')) {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Heavy);
      setTimeout(() => { try { Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium); } catch {} }, 120);
    } else if (em.includes('sad') || em.includes('fear'))
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
    else if (em.includes('think') || em.includes('focus'))
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Soft);
    else await Haptics.selectionAsync();
  } catch {}
};


export default function LivingWorld() {
  const userId = useTwinStore(s => s.userId) || '';
  const scheme = useColorScheme();
  const isDark = scheme !== 'light';
  const { colors: themeColors } = useAppTheme();
  const colors = isDark ? ThemeColors.dark : themeColors;
  const rtl = useRTL();
  const router = useRouter();
  const lang = rtl.isRTL ? 'ar' : 'en';

  const [inputText, setInputText] = useState('');
  const [messages, setMessages] = useState<Array<{ id: string; sender: 'user' | 'twin'; text: string }>>([]);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [isThinking, setIsThinking] = useState(false);
  const [isVisioning, setIsVisioning] = useState(false);
  const [wing, setWing] = useState<string | null>(null);
  const [activeWing, setActiveWing] = useState<string | null>(null);
  const [wingData, setWingData] = useState<Array<{ k: string; v: string; id?: string }>>([]);
  const [uploadingFile, setUploadingFile] = useState(false);
  const [online, setOnline] = useState(true);
  const [diag, setDiag] = useState('');
  const [tele, setTele] = useState<{ n: number; hb: number | null } | null>(null);
  const [gating, setGating] = useState<any>(null);

  const msgCount = useRef(0);
  const wingT = useRef<any>(null);
  const scrollRef = useRef<ScrollView>(null);
  const brain = useTwinBrain(userId, lang);
  const voicePresence = useVoicePresence();
  const lastEmotion = useRef<string>('calm');

  const light = useCallback((w: string, ms = 2600) => {
    setWing(w);
    if (wingT.current) clearTimeout(wingT.current);
    wingT.current = setTimeout(() => setWing(null), ms);
  }, []);

  useEffect(() => {
    // Keep the screen toggle authoritative to the hook's real recorder state.
    // AppState background shutdown can end recording without passing through the button.
    setIsListening(voicePresence.isRecording);
    if (voicePresence.isRecording) stateBus.patch({ voiceLevel: voicePresence.level, listening: true });
    else {
      if (!stateBus.getState().speaking) stateBus.patch({ voiceLevel: 0 });
      stateBus.patch({ listening: false });
    }
  }, [voicePresence.level, voicePresence.isRecording]);



  useEffect(() => {
    if (!userId) return;
    try { const { bootstrapCoordinator } = require('../src/core/BootstrapCoordinator'); bootstrapCoordinator.refreshUser(userId).catch(() => {}); } catch {}
    try { require('../lib/analytics').initAnalytics(); } catch {}
    try { getVoice()?.start?.(); } catch {}
    try { const { refreshPlace } = require('../engine/place/PlaceBridge'); refreshPlace(userId); } catch {}
    light('perception', 3000);
    // Absence summary is not a backend capability yet; do not issue a guaranteed 404.
    (async () => { try { const last = await AsyncStorage.getItem('ritual_day'); const today = new Date().toDateString(); if (last !== today) { const r: any = await apiGet('/api/ritual/next'); if (r?.text) { setMessages(prev => [...prev, { id: 'ritual', sender: 'twin', text: r.text }]); await AsyncStorage.setItem('ritual_day', today); } } } catch {} })();
    const u1 = EventBus.on('MEMORY_SURFACED', () => light('memory'));
    const u2 = EventBus.on('MILESTONE_REACHED', () => light('goals'));
    return () => {
      try { getVoice()?.stop?.(); } catch {}
      try { u1?.(); u2?.(); } catch {}
    };
  }, [userId]);

  useEffect(() => { (async () => { try { const o: any = await apiGet('/api/economy/overview'); setGating(o?.gating || null); } catch {} })(); }, [userId]);

  useEffect(() => {
    if (!userId) return;
    (async () => { try {
      const N: any = require('expo-notifications');
      N.setNotificationHandler?.({ handleNotification: async () => ({ shouldShowAlert: true, shouldPlaySound: true, shouldSetBadge: false }) });
      const st = await N.getPermissionsAsync?.();
      if (st?.granted !== true) await N.requestPermissionsAsync?.();
      const tok = await N.getExpoPushTokenAsync?.();
      if (tok?.data) await apiPost('/api/economy/push-token', { token: tok.data });
    } catch {} })();
  }, [userId]);

  useEffect(() => {
    if (!userId) return;
    let alive = true;
    // The production API exposes authenticated REST energy status, not a
    // /ws/live endpoint. Poll the supported contract using the bearer token
    // rather than opening an unauthenticated WebSocket with a user_id query.
    const refreshEnergy = async () => {
      try {
        const result: any = await apiGet('/api/economy/energy/status');
        const energy = Number(result?.energy);
        if (alive && Number.isFinite(energy)) {
          stateBus.patch({ energy: clamp01(energy) });
        }
      } catch {
        // The screen remains usable when the optional presence refresh is unavailable.
      }
    };
    void refreshEnergy();
    const interval = setInterval(() => { void refreshEnergy(); }, 30000);
    return () => {
      alive = false;
      clearInterval(interval);
    };
  }, [userId]);

  useEffect(() => {
    let active = true;
    setMessages([]);
    setHistoryLoaded(false);
    if (!userId) {
      setHistoryLoaded(true);
      return () => { active = false; };
    }
    const key = 'mytwin_chat_history_' + userId;
    AsyncStorage.getItem(key).then(raw => {
      if (!active || !raw) return;
      try {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) setMessages(parsed.slice(-100));
      } catch {}
    }).catch(() => {}).finally(() => {
      if (active) setHistoryLoaded(true);
    });
    return () => { active = false; };
  }, [userId]);

  useEffect(() => {
    if (!historyLoaded || !userId) return;
    const safeHistory = messages.filter(item => typeof item.text === 'string' && item.text.trim()).slice(-100);
    AsyncStorage.setItem('mytwin_chat_history_' + userId, JSON.stringify(safeHistory)).catch(() => {});
  }, [messages, historyLoaded, userId]);

  useEffect(() => { if (userId) void economyEngine.initialize(userId); }, [userId]);

  useEffect(() => {
    if (!userId) return;
    let alive = true;
    const load = async () => {
      try {
        const d: any = await apiGet('/api/system/status');
        if (alive) {
          setTele({ n: d?.engines_count ?? 0, hb: d?.last_heartbeat_sec_ago ?? null });
          setOnline(true);
        }
      } catch {
        if (alive) setOnline(false);
      }
    };
    load();
    const iv = setInterval(load, 60000);

    const sendSnap = async () => {
      try {
        const scopes = new Set(await twinEyeIntegrationService.getActiveConsents());
        if (!alive) return;
        const sn: any = devicePresenceEngine.getSensors();
        const snapshot: any = {
          battery: typeof sn.deviceBattery === 'number' ? sn.deviceBattery : undefined,
          night: sn.isNightTime === true,
          weather: typeof sn.weatherCondition === 'string' ? sn.weatherCondition : 'unknown',
        };
        if (scopes.has('activity')) {
          snapshot.steps = sn.stepCount;
          snapshot.walking = sn.userWalking === true;
        }
        if (scopes.has('microphone') && typeof sn.audioLevel === 'number') {
          snapshot.audio_level = sn.audioLevel;
        }
        if (scopes.has('camera')) {
          snapshot.face_detected = sn.faceDetected === true;
        }
        if (scopes.has('location')) {
          const place = getSharedPlace();
          if (place) snapshot.place = place;
        }
        await apiPost('/api/perception/snapshot', snapshot);
      } catch {
        // Consent lookup or snapshot failure is fail-closed; no sensitive data is retried blindly.
      }
    };
    void sendSnap();
    const snapIv = setInterval(() => { void sendSnap(); }, 300000);
    return () => {
      alive = false;
      clearInterval(iv);
      clearInterval(snapIv);
    };
  }, [userId]);

  const showInterstitial = useCallback(() => {
    // Production ad serving stays off until real publisher/unit IDs are configured.
    msgCount.current += 1;
    if (msgCount.current % 6 !== 0) return;
    const unitId = getAdUnitId('interstitial');
    if (!unitId) return;
    try {
      const g: any = require('react-native-google-mobile-ads');
      const ad = g.InterstitialAd.createForAdRequest(unitId, { requestNonPersonalizedAdsOnly: true });
      const un = ad.addAdEventListener?.(g.AdEventType.LOADED, () => { try { ad.show(); } catch {} });
      ad.load();
      setTimeout(() => { try { un?.(); } catch {} }, 30000);
    } catch {}
  }, []);

  const openWing = useCallback(async (key: string) => {
    setActiveWing(key); light(key, 1500);
    try {
      if (key === 'memory') {
        const d: any = await apiGet('/api/memories');
        const arr = Array.isArray(d) ? d : (d?.memories || []);
        setWingData(arr.slice(0, 8).map((m: any) => ({ k: m.layer || m.type || 'ذكرى', v: String(m.content || m.text || '').slice(0, 60) })));
      } else if (key === 'goals') {
        const d: any = await apiGet('/api/goals');
        const arr = Array.isArray(d) ? d : (d?.goals || []);
        setWingData(arr.slice(0, 8).map((g: any) => ({ k: g.status || 'هدف', v: String(g.title || g.text || '').slice(0, 60) })));
      } else if (key === 'dreams') {
        if (gating && gating.dreams_enabled === false) { setWingData([{ k: 'مقفل 🔒', v: 'ترقية إلى Premium لفتح الأحلام' }]); return; }
        const d: any = await apiGet(`/api/dreams/history/${encodeURIComponent(userId)}`);
        const arr = Array.isArray(d) ? d : (d?.dreams || []);
        setWingData(arr.slice(0, 8).map((x: any) => ({ k: x.kind || 'حلم', v: String(x.summary || x.text || '').slice(0, 60) })));
      } else if (key === 'files') {
        const d: any = await apiGet('/api/files?limit=30&offset=0');
        const arr = Array.isArray(d?.files) ? d.files : [];
        setWingData(arr.map((file: any) => ({
          id: String(file.id),
          k: String(file.mime_type || 'ملف').split('/').pop() || 'ملف',
          v: String(file.file_name || 'ملف') + ' · ' + Math.max(1, Math.round(Number(file.size_bytes || 0) / 1024)) + ' KB',
        })));
      } else if (key === 'perception') {
        const s: any = devicePresenceEngine.getSensors();
        setWingData([
          { k: 'الحركة', v: s.userWalking ? 'يمشي معك' : s.userStationary ? 'ساكن' : 'متحرك' },
          { k: 'الإضاءة', v: String(s.lightLevel ?? '—') },
          { k: 'البطارية', v: `${s.deviceBattery ?? '—'}%` },
          { k: 'الوقت', v: s.isNightTime ? 'ليل' : 'نهار' },
          { k: 'المكان', v: getSharedPlace() || 'غير معروف' },
        ]);
      } else if (key === 'emotion') {
        const st = stateBus.getState();
        setWingData([
          { k: 'الشعور', v: st.emotionValence > 0.3 ? 'دافئ' : st.emotionValence < -0.3 ? 'متكدر' : 'هادئ' },
          { k: 'الطاقة', v: `${Math.round(st.energy * 100)}%` },
          { k: 'الارتباط', v: `${Math.round(st.connection * 100)}%` },
          { k: 'الفضول', v: `${Math.round(st.curiosity * 100)}%` },
        ]);
      } else {
        setWingData([{ k: 'الحدس', v: 'أتعلم من سياقاتك وستزداد حدسي مع كل حوار.' }]);
      }
    } catch (e: any) {
      setWingData([{ k: 'تنبيه', v: String(e?.message || e).slice(0, 80) }]);
    }
  }, [userId, light, gating]);

  const openStoredFile = useCallback(async (fileId: string) => {
    try {
      const result = await fileStorageService.getDownload(fileId);
      if (!result?.url) throw new Error('DOWNLOAD_URL_UNAVAILABLE');
      await Linking.openURL(result.url);
    } catch (error: any) {
      Alert.alert(lang === 'ar' ? 'تعذر فتح الملف' : 'Unable to open file', String(error?.message || error).slice(0, 120));
    }
  }, [lang]);

  const deleteStoredFile = useCallback((fileId: string) => {
    Alert.alert(
      lang === 'ar' ? 'حذف الملف' : 'Delete file',
      lang === 'ar' ? 'سيُحذف الملف الخاص نهائيًا.' : 'This private file will be permanently deleted.',
      [
        { text: lang === 'ar' ? 'إلغاء' : 'Cancel', style: 'cancel' },
        { text: lang === 'ar' ? 'حذف' : 'Delete', style: 'destructive', onPress: () => {
          void (async () => {
            try {
              await fileStorageService.delete(fileId);
              await openWing('files');
            } catch (error: any) {
              Alert.alert(lang === 'ar' ? 'تعذر الحذف' : 'Delete failed', String(error?.message || error).slice(0, 120));
            }
          })();
        }},
      ],
    );
  }, [lang, openWing]);

  const handleFileUpload = useCallback(async () => {
    if (uploadingFile) return;
    setUploadingFile(true);
    try {
      const uploaded = await fileStorageService.pickAndUpload();
      if (uploaded) {
        setDiag(lang === 'ar' ? 'تم حفظ ' + uploaded.file_name + ' بشكل خاص' : uploaded.file_name + ' saved privately');
        await openWing('files');
      }
    } catch (error: any) {
      Alert.alert(
        lang === 'ar' ? 'تعذر رفع الملف' : 'File upload failed',
        String(error?.message || error).slice(0, 140),
      );
    } finally {
      setUploadingFile(false);
    }
  }, [uploadingFile, lang, openWing]);

  const handleSend = useCallback(async () => {
    if (!inputText.trim() || isThinking) return;
    const text = inputText.trim();
    setInputText('');
    const uid = Date.now().toString();
    const tid = (Date.now() + 1).toString();
    setMessages(prev => [...prev, { id: uid, sender: 'user', text }, { id: tid, sender: 'twin', text: '' }]);
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 100);
    EventBus.emit('USER_SEND_MESSAGE', {});
    stateBus.patch({ thinking: true, listening: false });
    light('intuition');
    setIsThinking(true);
    try { Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light); } catch {}
    try {
      let streamedReply = '';
      const response: any = await brain.sendMessage(enrich(text), (chunk: string) => {
        streamedReply += chunk;
        setMessages(prev => prev.map(m => m.id === tid ? { ...m, text: streamedReply } : m));
      });
      setOnline(true); setDiag('');
      const silence = Number(response?.silence_ms || 0);
      if (silence > 0) await new Promise(r => setTimeout(r, Math.min(silence, 3500)));
      stateBus.patch({ thinking: false });
      const newEmo = String(response?.emotion?.primaryEmotion || response?.twin_emotional_state?.current_emotion || response?.emotion?.primary || response?.emotion || 'calm').toLowerCase();
      if (newEmo !== lastEmotion.current) { lastEmotion.current = newEmo; emotionHaptic(newEmo); }
      if (response?.memory_surfaced) { EventBus.emit('MEMORY_SURFACED', {}); light('memory', 2000); }
      if (response?.goals_updated) light('goals', 2000);
      light('emotion', 1800);
      const replyText = String(response?.reply || streamedReply || response?.text || '...');
      setMessages(prev => prev.map(m => m.id === tid ? { ...m, text: replyText } : m));
      setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 150);
      // Voice output is requested from the voice adapter. Do not infer a
      // speaking state or waveform from reply length: only real voice-engine
      // lifecycle events may assert speaking/voiceLevel.
      try {
        if (replyText.length > 2) getVoice()?.speak?.(replyText, newEmo);
      } catch {}
      if (gating?.ads_in_chat) showInterstitial();
      track('message_sent', { emotion: newEmo, lang });
    } catch (e: any) {
      if (e?.message === "CHAT_STREAM_CANCELLED") return;
      const isNet = String(e?.message || '').toLowerCase().includes('network');
      const errText = isNet
        ? (lang === 'ar' ? 'يحتاج هذا إلى اتصال. ما زلت هنا.' : 'Needs a connection.')
        : (lang === 'ar' ? 'أنا هنا. أصغي إليك.' : 'I am here.');
      setMessages(prev => prev.map(m => m.id === tid ? { ...m, text: errText } : m));
      stateBus.patch({ thinking: false, speaking: false });
      setDiag(String(e?.message || e).slice(0, 60));
      if (!isNet) setOnline(false);
    } finally {
      setIsThinking(false);
      stateBus.patch({ thinking: false });
    }
  }, [inputText, isThinking, userId, light, lang, brain, gating, showInterstitial]);

  const handleVision = useCallback(async () => {
    if (isVisioning) return;
    const capture = async () => {
      setIsVisioning(true); stateBus.patch({ thinking: true, camera: true });
      try {
        const r = await safeShareVision(userId, lang);
        if (r) {
          try { Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success); } catch {}
          setMessages(prev => [...prev, { id: Date.now().toString(), sender: 'twin', text: `👁 ${r.scene}${r.place ? `\n📍 ${r.place}` : ''}` }]);
          light('intuition'); light('memory');
          try { getVoice()?.speak?.(r.scene, 'curious'); } catch {}
        }
      } catch (e: any) {
        setDiag('VISION: ' + String(e?.message || e).slice(0, 60));
      } finally {
        setIsVisioning(false);
        stateBus.patch({ thinking: false, camera: false });
      }
    };

    try {
      const scopes = await twinEyeIntegrationService.getActiveConsents();
      if (!scopes.includes('camera')) {
        Alert.alert(
          lang === 'ar' ? 'إذن استخدام الكاميرا' : 'Camera permission',
          lang === 'ar'
            ? 'ستُستخدم الكاميرا لتحليل المشهد الذي تختار مشاركته مع MyTwin. لن تُحفظ الصورة الخام في ذاكرة MyTwin. هل توافق لمدة 30 يومًا؟'
            : 'The camera will analyze a scene you choose to share with MyTwin. Raw images are not stored in MyTwin memory. Enable camera consent for 30 days?',
          [
            { text: lang === 'ar' ? 'إلغاء' : 'Cancel', style: 'cancel' },
            {
              text: lang === 'ar' ? 'موافقة' : 'Allow',
              onPress: () => {
                void (async () => {
                  try {
                    await twinEyeIntegrationService.updateConsent('camera', true, 30);
                    await capture();
                  } catch (error: any) {
                    setDiag('CAMERA CONSENT: ' + String(error?.message || error).slice(0, 60));
                  }
                })();
              },
            },
          ],
        );
        return;
      }
      await capture();
    } catch (error: any) {
      setDiag('CAMERA CONSENT: ' + String(error?.message || error).slice(0, 60));
    }
  }, [userId, lang, isVisioning, light]);

  const toggleListening = useCallback(async () => {
    if (isListening) {
      const uri = await voicePresence.stopRecording();
      setIsListening(false); stateBus.patch({ listening: false });
      if (uri) {
        try {
          const scopes = await twinEyeIntegrationService.getActiveConsents();
          if (!scopes.includes('microphone')) {
            setDiag(lang === 'ar' ? 'انتهى إذن الميكروفون؛ لم يتم إرسال التسجيل.' : 'Microphone consent expired; recording was not uploaded.');
            return;
          }
          stateBus.patch({ thinking: true });
          const b64 = await FileSystem.readAsStringAsync(uri, { encoding: FileSystem.EncodingType.Base64 });
          const res: any = await apiPost('/api/stt/transcribe', { audio_base64: b64, language: lang, user_id: userId });
          if (res?.text) setInputText(prev => (prev ? prev + ' ' : '') + res.text);
        } catch (e: any) { setDiag('STT: ' + String(e?.message || e).slice(0, 60)); }
        finally { stateBus.patch({ thinking: false }); }
      }
    } else {
      const beginRecording = async () => {
        const ok = await voicePresence.startRecording();
        if (ok) {
          setIsListening(true);
          stateBus.patch({ listening: true });
          try { Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium); } catch {}
        }
      };
      try {
        const scopes = await twinEyeIntegrationService.getActiveConsents();
        if (!scopes.includes('microphone')) {
          Alert.alert(
            lang === 'ar' ? 'إذن استخدام الميكروفون' : 'Microphone permission',
            lang === 'ar'
              ? 'سيُستخدم الصوت لتحويل كلامك إلى نص. لن تُحفظ ملفات التسجيل الخام في ذاكرة MyTwin. هل توافق على تفعيل الميكروفون لمدة 30 يومًا؟'
              : 'Audio is used to transcribe your speech. Raw recordings are not stored in MyTwin memory. Enable microphone consent for 30 days?',
            [
              { text: lang === 'ar' ? 'إلغاء' : 'Cancel', style: 'cancel' },
              {
                text: lang === 'ar' ? 'موافقة' : 'Allow',
                onPress: () => {
                  void (async () => {
                    try {
                      await twinEyeIntegrationService.updateConsent('microphone', true, 30);
                      await beginRecording();
                    } catch (error: any) {
                      setDiag('MIC CONSENT: ' + String(error?.message || error).slice(0, 60));
                    }
                  })();
                },
              },
            ],
          );
          return;
        }
        await beginRecording();
      } catch (error: any) {
        setDiag('MIC CONSENT: ' + String(error?.message || error).slice(0, 60));
      }
    }
  }, [isListening, lang, userId, voicePresence]);

  const accent = isDark ? '#9B6FFF' : '#6B3FD4';
  const bg = isDark ? '#06030F' : '#F5F3FF';
  const card = isDark ? '#120820' : '#FFFFFF';
  const border = isDark ? '#FFFFFF15' : '#00000010';
  const textC = isDark ? '#E8DEFF' : '#1A0840';
  const textSub = isDark ? '#FFFFFF50' : '#00000050';

  const statusLine = tele
    ? (rtl.isRTL
      ? `${tele.n} محركًا • ${tele.hb != null ? `نبض ${tele.hb}ث` : 'نشط'} • ${online ? 'متصل' : 'دون اتصال'}`
      : `${tele.n} engines • ${tele.hb != null ? `${tele.hb}s ago` : 'active'} • ${online ? 'online' : 'offline'}`)
    : (online ? (rtl.isRTL ? 'متصل' : 'online') : (rtl.isRTL ? 'دون اتصال' : 'offline'));

  return (
    <KeyboardAvoidingView style={[styles.container, { backgroundColor: bg }]} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
      <TouchableOpacity
        activeOpacity={0.92}
        onPress={() => { try { Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Soft); } catch {} presenceBridge.touch(); light('emotion', 1500); }}
        onLongPress={() => { try { Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Heavy); } catch {} EventBus.emit('OPEN_SOUL_OBSERVATORY', {}); }}
        style={styles.entityWrapper}
      >
        <ConsciousBeing size={Math.min(height * 0.3, 280)} />
      </TouchableOpacity>

      <View style={styles.capBlock}>
        <View style={styles.wingsRow}>
          {WINGS.map(w => (
            <TouchableOpacity
              key={w.key}
              onPress={() => openWing(w.key)}
              style={[styles.wing, { borderColor: border }, wing === w.key && { backgroundColor: accent + '22', borderColor: accent }]}
            >
              <w.Icon size={15} stroke={wing === w.key ? accent : textSub} />
              <Text style={[styles.wingText, { color: wing === w.key ? accent : textSub }]}>
                {rtl.isRTL ? w.label : w.key}
              </Text>
            </TouchableOpacity>
          ))}
          <TouchableOpacity
            onPress={() => router.push('/projects')}
            style={[styles.wing, { borderColor: accent + '88', backgroundColor: accent + '12' }]}
            accessibilityRole="button"
            accessibilityLabel={rtl.isRTL ? 'مشاريعي' : 'My projects'}
          >
            <Briefcase size={15} stroke={accent} />
            <Text style={[styles.wingText, { color: accent }]}>{rtl.isRTL ? 'مشاريعي' : 'Projects'}</Text>
          </TouchableOpacity>
        </View>
        <Text style={[styles.status, { color: textSub }]}>
          {statusLine}{getSharedPlace() ? ` • 📍 ${getSharedPlace()}` : ''}{diag ? ` • ${diag}` : ''}
        </Text>
      </View>

      {activeWing && (
        <View style={[styles.panel, { backgroundColor: card + 'EE', borderColor: accent + '33' }]}>
          <View style={styles.panelHead}>
            <Text style={[styles.panelTitle, { color: textC }]}>{WINGS.find(w => w.key === activeWing)?.label}</Text>
            <TouchableOpacity onPress={() => setActiveWing(null)}><X size={20} stroke={textSub} /></TouchableOpacity>
          </View>
          <ScrollView style={{ maxHeight: 180 }}>
            {wingData.length === 0 && <Text style={{ color: textSub, padding: 8 }}>لا بيانات بعد — سأتعلم منك.</Text>}
            {wingData.map((d, i) => (
              <TouchableOpacity
                key={d.id || i}
                activeOpacity={d.id ? 0.7 : 1}
                disabled={!d.id}
                onPress={() => d.id && openStoredFile(d.id)}
                onLongPress={() => d.id && deleteStoredFile(d.id)}
                style={[styles.panelRow, { borderBottomColor: border }]}
              >
                <Text style={{ color: accent, fontSize: 11, width: 70 }}>{d.k}</Text>
                <Text style={{ color: textC, fontSize: 13, flex: 1 }}>{d.v}</Text>
                {d.id ? <Download size={15} stroke={accent} /> : null}
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}

      <ScrollView ref={scrollRef} style={styles.conversationContainer} contentContainerStyle={{ paddingBottom: 110 }}>
        {messages.map(msg => (
          <View key={msg.id} style={[styles.bubble, msg.sender === 'user' ? styles.userBubble : styles.twinBubble, { backgroundColor: msg.sender === 'user' ? accent + '20' : card, borderColor: border }]}>
            <Text style={[styles.msgText, { color: textC }]}>{msg.text || (isThinking && msg.sender === 'twin' ? '...' : '')}</Text>
          </View>
        ))}
        <StudyCapability />
        <DeveloperLabCapability />
        <BusinessCapability />
        <ContentCreatorCapability />
        <DreamCapability />
        <LifeCoachCapability />
        <TaskManagerCapability />
        <AIImageCapability />
        <SmartHomeCapability />
      </ScrollView>

      <View style={[styles.inputContainer, { backgroundColor: card, borderColor: border }]}>
        <TouchableOpacity onPress={toggleListening} style={[styles.voiceBtn, isListening && { backgroundColor: accent + '22' }]}>
          {isListening ? <MicOff size={22} stroke={accent} /> : <Mic size={22} stroke={textSub} />}
        </TouchableOpacity>
        <TouchableOpacity onPress={handleFileUpload} disabled={uploadingFile} style={[styles.voiceBtn, uploadingFile && { opacity: 0.45 }]}>
          <FileText size={21} stroke={uploadingFile ? accent : textSub} />
        </TouchableOpacity>
        <TouchableOpacity onPress={() => { if (gating && gating.vision_enabled === false) { try { router.push('/paywall'); } catch {} } else handleVision(); }} style={styles.voiceBtn}>
          <Camera size={22} stroke={isVisioning ? accent : textSub} />
        </TouchableOpacity>
        <TextInput
          style={[styles.input, { textAlign: rtl.textAlign, color: textC }]}
          value={inputText}
          onChangeText={setInputText}
          onSubmitEditing={handleSend}
          editable={!isThinking}
          placeholder={rtl.isRTL ? 'اكتب رسالتك...' : 'Write your message...'}
          placeholderTextColor={textSub}
          multiline
        />
        <TouchableOpacity onPress={handleSend} disabled={isThinking} style={styles.voiceBtn}>
          <Send size={22} stroke={isThinking ? textSub : accent} />
        </TouchableOpacity>
      </View>

      <SoulObservatory />
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  entityWrapper: { position: 'absolute', top: 0, left: 0, right: 0, height: height * 0.34, alignItems: 'center', justifyContent: 'center' },
  capBlock: { position: 'absolute', top: height * 0.33, left: 0, right: 0, alignItems: 'center' },
  wingsRow: { flexDirection: 'row', justifyContent: 'center', gap: 6, flexWrap: 'wrap', paddingHorizontal: 12 },
  wing: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 14, borderWidth: 1 },
  wingText: { fontSize: 11 },
  status: { marginTop: 6, fontSize: 10, opacity: 0.75, textAlign: 'center', paddingHorizontal: 10 },
  panel: { position: 'absolute', top: height * 0.33 + 66, left: 14, right: 14, borderRadius: 18, borderWidth: 1, padding: 12, zIndex: 5 },
  panelHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  panelTitle: { fontSize: 15, fontWeight: '700' },
  panelRow: { flexDirection: 'row', gap: 8, paddingVertical: 8, borderBottomWidth: 0.5 },
  conversationContainer: { flex: 1, marginTop: height * 0.33 + 70, paddingHorizontal: 20 },
  bubble: { maxWidth: '80%', padding: 14, borderRadius: 20, marginBottom: 8, borderWidth: 0.5 },
  userBubble: { alignSelf: 'flex-end' },
  twinBubble: { alignSelf: 'flex-start' },
  msgText: { fontSize: 16, lineHeight: 24 },
  inputContainer: { flexDirection: 'row', alignItems: 'center', padding: 8, marginHorizontal: 14, marginBottom: 32, borderRadius: 24, borderWidth: 1 },
  voiceBtn: { padding: 8, borderRadius: 20 },
  input: { flex: 1, fontSize: 16, paddingHorizontal: 8, maxHeight: 100 },
});
