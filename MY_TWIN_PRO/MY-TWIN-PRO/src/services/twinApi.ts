import { apiPost, apiGet, apiStream } from '../../lib/httpClient';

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
  _userId?: string
): Promise<ChatResponse> {
  const response = await apiPost('/api/chat', {
    message,
    history,
    lang,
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
  let errorReported = false;
  try {
    const result = await apiStream(
      '/api/chat/stream',
      { message, lang },
      onChunk,
      onDone,
      (error) => {
        errorReported = true;
        onError(error);
      },
    );
    if (!result || typeof result.reply !== 'string' || !result.reply) {
      throw new Error('CHAT_STREAM_FINAL_MISSING_REPLY');
    }
  } catch (error: any) {
    if (!errorReported) onError(error?.message || 'CHAT_STREAM_FAILED');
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

export async function storeMemory(_userId: string, content: string, type: string, importance: number): Promise<any> {
  const response = await apiPost('/api/memories/store', {
    content,
    type,
    importance,
  });
  return response;
}

export async function getRelationshipHealth(_userId: string): Promise<any> {
  const response = await apiGet('/api/relationship/health');
  return response;
}

export async function getRelationshipInsights(_userId: string): Promise<any> {
  // Identity is derived from the bearer token by the backend.
  const [state, attachment, journey] = await Promise.all([
    apiGet('/api/relationship/state'),
    apiGet('/api/relationship/attachment'),
    apiGet('/api/relationship/journey'),
  ]);
  return { state, attachment, journey };
}
