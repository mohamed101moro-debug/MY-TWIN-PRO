import { useState, useCallback, useRef, useEffect } from 'react';
import { unifiedBrainBridge, UnifiedResponse, PerceptionData } from '../core/UnifiedBrainBridge';
import { perceptionEngine } from '../../engine/perception/PerceptionEngine';
import { unifiedPerceptionEngine } from '../../engine/perception/UnifiedPerceptionEngine';
import { devicePresenceEngine } from '../../engine/device/DevicePresenceEngine';
import { sharedPresence } from '../../engine/vision/VisionBridge';
import { presenceEngine } from '../../engine/presence/PresenceEngine';
import { stateBus } from '../core/StateBus';
import { EventBus } from '../core/EventBus';
import { useTwinStore } from '../../store/useTwinStore';
import { capabilityResolver } from '../coordinators/CapabilityResolver';
/** المنسق النحيف: حواس → خلفية → جسد. المسار الوحيد للدردشة. */
export function useTwinBrain(initialUserId: string = '', initialLang: string = 'ar') {
  const [isThinking, setIsThinking] = useState(false);
  const bridgeRef = useRef(unifiedBrainBridge);
  const activeStreamRef = useRef<AbortController | null>(null);
  const activeRequestRef = useRef<object | null>(null);
  useEffect(() => () => { activeStreamRef.current?.abort(); }, []);
  const tier = useTwinStore(s => s.tier) || 'free';
  bridgeRef.current.setUserId(initialUserId); bridgeRef.current.setLang(initialLang);
  const sendMessage = useCallback(async (message: string, onChunk?: (text: string) => void): Promise<UnifiedResponse> => {
    activeStreamRef.current?.abort();
    const requestToken = {};
    const controller = onChunk ? new AbortController() : null;
    activeRequestRef.current = requestToken;
    activeStreamRef.current = controller;
    setIsThinking(true);
    EventBus.emit('AI_START_THINKING', { intent: message, confidence: 0.8 });
    stateBus.patch({ thinking: true, focus: 0.8 });
    try {
      const perception = perceptionEngine.analyze(message);
      await unifiedPerceptionEngine.evaluate();
      const sensors = devicePresenceEngine.getSensors();
      const device_info = {
        battery_level: sensors.deviceBattery, device_type: 'phone', os: 'expo',
        weather: sensors.weatherCondition, is_night: sensors.isNightTime, user_walking: sensors.userWalking,
        audio_level: sensors.audioLevel, light_level: sensors.lightLevel,
        place: sharedPresence.place || undefined, vision_summary: sharedPresence.vision_summary || undefined,
        contextual_prompt: unifiedPerceptionEngine.getContextualPrompt(),
      };
      const perceptionData: PerceptionData = { typingSpeed: perception.typingSpeed, messageLength: message.length, absenceDurationMinutes: perception.absenceDuration, timeOfDay: perception.timeOfDay, userState: perception.userState };
      const intent = capabilityResolver.resolve(message);
      const backendCapability: Record<string, string> = {
        study: 'study',
        business: 'business',
        dream: 'dream',
        life_coach: 'life_coach',
        content_creator: 'creator',
        code_lab: 'code_lab',
        task_manager: 'task_manager',
        ai_image: 'image_lab',
        smart_home: 'smart_home',
      };
      const requestedCapability = intent.confidence >= 0.6 && intent.capability !== 'general'
        ? backendCapability[intent.capability]
        : undefined;
      const response = await bridgeRef.current.process(message, perceptionData, tier, device_info, requestedCapability, onChunk, controller?.signal);
      // The backend is authoritative: never open a protected panel after a denied capability request.
      if (requestedCapability && response && !response.capability_denied) {
        capabilityResolver.activate(intent.capability);
      }
      if (response) {
        (stateBus as any).updateFromUnifiedResponse?.(response);
        if (response.twin_emotional_state) presenceEngine.setEmotion(response.twin_emotional_state.current_emotion || 'neutral', response.twin_emotional_state.intensity || 0.5);
        const expr = (response as any).expression_intent;
        if (expr) {
          if ((expr.smile || 0) > 0.4) stateBus.patch({ connection: Math.min(1, stateBus.getState().connection + 0.12) });
          if ((expr.concern || 0) > 0.4) stateBus.patch({ emotionValence: -0.35 * expr.concern });
        }
      }
      return response;
    } finally {
      if (activeRequestRef.current === requestToken) {
        activeRequestRef.current = null;
        activeStreamRef.current = null;
        setIsThinking(false);
        stateBus.patch({ thinking: false });
        EventBus.emit('AI_FINISH_THINKING', {});
      }
    }
  }, [tier]);
  return { isThinking, sendMessage };
}
