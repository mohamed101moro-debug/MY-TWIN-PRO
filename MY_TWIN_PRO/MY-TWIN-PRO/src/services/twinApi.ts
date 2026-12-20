import { apiPost, apiGet } from '../../lib/httpClient';

export interface ChatResponse {
  reply: string;
  provider: string;
  use_voice?: boolean;
  twin_emotional_state?: {
    current_emotion: string;
    real_emotion?: string;
    confidence?: number;
    intensity?: number;
    recommendation?: string;
    cultural_analysis?: string;
    is_culturally_disguised?: boolean;
  };
  relationship_update?: {
    bond_level: number;
    stage: string;
    trust: number;
    trend: 'improving' | 'declining' | 'stable';
  };
}

export interface TwinStateResponse {
  mood: string;
  energy_level: number;
  presence_level: number;
}

export async function sendMessage(
  message: string,
  history: Array<{ role: string; content: string }>,
  lang: string,
  userId?: string
): Promise<ChatResponse> {
  const response = await apiPost('/api/chat', {
    message,
    history,
    lang,
    user_id: userId,
  });
  return response as ChatResponse;
}

export async function streamMessage(
  message: string,
  onChunk: (text: string) => void,
  onDone: () => void,
  onError: (err: string) => void,
  lang?: string
): Promise<void> {
  try {
    const response = await apiPost('/api/chat', { message, lang });
    const reply = typeof response?.reply === 'string' ? response.reply : '';
    if (!reply) throw new Error('CHAT_RESPONSE_MISSING_REPLY');
    // The production API currently exposes a single-response chat contract.
    // Preserve the callback interface without calling a nonexistent stream route.
    onChunk(reply);
    onDone();
  } catch (e: any) {
    onError(e.message || 'Stream error');
  }
}

export async function getTwinState(userId: string, lang: string): Promise<TwinStateResponse> {
  const response = await apiGet(`/api/twin/state?lang=${encodeURIComponent(lang)}`);
  return response as TwinStateResponse;
}

export async function getRecentMemories(userId: string, limit: number = 5): Promise<any> {
  const response = await apiGet(`/api/memories?limit=${limit}`);
  return response;
}

export async function storeMemory(userId: string, content: string, type: string, importance: number): Promise<any> {
  const response = await apiPost('/api/memories/store', {
    user_id: userId,
    content,
    type,
    importance,
  });
  return response;
}

export async function getRelationshipHealth(userId: string): Promise<any> {
  const response = await apiGet(`/api/relationship/health?user_id=${encodeURIComponent(userId)}`);
  return response;
}

export async function getRelationshipInsights(userId: string): Promise<any> {
  const encodedUserId = encodeURIComponent(userId);
  const [state, attachment, journey] = await Promise.all([
    apiGet(`/api/relationship/state?user_id=${encodedUserId}`),
    apiGet(`/api/relationship/attachment?user_id=${encodedUserId}`),
    apiGet(`/api/relationship/journey?user_id=${encodedUserId}`),
  ]);
  return { state, attachment, journey };
}
