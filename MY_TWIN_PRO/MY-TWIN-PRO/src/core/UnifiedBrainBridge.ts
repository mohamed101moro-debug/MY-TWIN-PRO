import { apiPost, apiGet, apiStream } from '../../lib/httpClient';

export interface PerceptionData {
  typingSpeed: number;
  messageLength: number;
  absenceDurationMinutes: number;
  timeOfDay: 'morning' | 'afternoon' | 'evening' | 'night';
  userState: 'hesitant' | 'excited' | 'tired' | 'focused' | 'distant' | 'normal';
}

export interface UnifiedResponse {
  reply: string;
  provider: string;
  tone: string;
  emotion: string;
  intensity: number;
  silence_ms: number;
  energy: number;
  bond_level: number;
  phase: string;
  latency_ms: number;
  limits: { can_send: boolean; remaining: number };
  memory_surfaced: any;
  suggested_question: string | null;
  twin_emotional_state: any;
  twin_state_update: any;
  extended?: any;
  capability_denied?: boolean;
  capability_reason?: string;
}

class UnifiedBrainBridge {
  private userId: string = '';
  private lang: string = 'ar';

  setUserId(id: string): void { this.userId = id; }
  setLang(lang: string): void { this.lang = lang; }

  async process(
    message: string,
    perception: PerceptionData,
    tier: string = 'free',
    deviceInfo: any = {},
    requestedCapability?: string,
    onChunk?: (text: string) => void,
    signal?: AbortSignal,
  ): Promise<UnifiedResponse> {
    const payload = {
      message, lang: this.lang,
      perception, tier, device_info: deviceInfo, requested_capability: requestedCapability,
    };
    if (onChunk) {
      const result = await apiStream(
        '/api/chat/stream',
        payload,
        onChunk,
        () => undefined,
        () => undefined,
        120000,
        signal,
      );
      return result as UnifiedResponse;
    }
    return await apiPost('/api/chat', payload) as UnifiedResponse;
  }

  // ✅ الطرق الجديدة المفقودة
  async storeMemory(type: string, content: string, importance: number = 50, emotion: string = 'neutral', relatedTo: string[] = []): Promise<void> {
    try {
      await apiPost('/api/memories/store', {
        type, content, importance, emotion, related_to: relatedTo,
      });
    } catch (e) {}
  }

  async getCapabilityMemory(capabilityType: string, limit: number = 10): Promise<any[]> {
    try {
      const response = await apiGet(`/api/memories/capability?capability=${encodeURIComponent(capabilityType)}&limit=${limit}`);
      return response?.memories || [];
    } catch (e) { return []; }
  }

  async getTwinState(): Promise<any> {
    try {
      return await apiGet('/api/twin/state') || {};
    } catch (e) { return {}; }
  }

  async getOnThisDay(limit: number = 5): Promise<any[]> {
    try {
      const response = await apiGet(`/api/memories/on_this_day?limit=${limit}`);
      return response?.memories || [];
    } catch (e) { return []; }
  }

  async getMostVisitedWorld(): Promise<string> {
    try {
      const memories = await this.getCapabilityMemory('world', 1);
      return memories.length > 0 ? (memories[0].content || memories[0].expressed_text || '') : '';
    } catch (e) { return ''; }
  }

  async getMostUsedCapability(): Promise<string> {
    try {
      const response = await apiGet(`/api/memories/most_used_capability`);
      return response?.capability || '';
    } catch (e) { return ''; }
  }

  async getMemoryCount(): Promise<number> {
    try {
      const response = await apiGet(`/api/memories/count`);
      return response?.count || 0;
    } catch (e) { return 0; }
  }

  async getCoreMemories(limit: number = 12): Promise<any[]> {
    try {
      const response = await apiGet(`/api/memories/core?limit=${limit}`);
      return response?.memories || [];
    } catch (e) { return []; }
  }

  async getRecentEmotions(limit: number = 5): Promise<string[]> {
    try {
      const response = await apiGet(`/api/memories/recent_emotions?limit=${limit}`);
      return response?.emotions || [];
    } catch (e) { return []; }
  }
}

export const unifiedBrainBridge = new UnifiedBrainBridge();
