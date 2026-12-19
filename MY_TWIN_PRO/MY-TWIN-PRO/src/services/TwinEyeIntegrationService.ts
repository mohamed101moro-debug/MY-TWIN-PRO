import { apiGet, apiPost } from '../../lib/httpClient';
import { presenceBridge } from '../core/PresenceBridge';

export type TwinEyeConsentScope =
  | 'camera'
  | 'microphone'
  | 'screen'
  | 'location'
  | 'calendar'
  | 'activity';

export type TwinEyeTask =
  | 'general'
  | 'emotional'
  | 'coding'
  | 'business'
  | 'study'
  | 'coaching';

export interface TwinEyeAIRequest {
  prompt: string;
  task?: TwinEyeTask;
  mode?: 'single' | 'parallel';
  selected_models?: string[];
  use_mytwin_context?: boolean;
  lang?: 'ar' | 'en';
}

export interface TwinEyeMemoryEvent {
  event_type: 'task_completed' | 'task_failed' | 'device_connected' | 'user_confirmed_note';
  summary: string;
  device_id?: string;
  occurred_at?: string;
}

class TwinEyeIntegrationService {
  async getMyTwinContext(query: string, lang: 'ar' | 'en' = 'ar'): Promise<any> {
    const normalized = query.trim();
    if (!normalized || normalized.length > 2000) {
      throw new Error('MYTWIN_CONTEXT_QUERY_INVALID');
    }
    return apiGet(
      `/api/twin-eye/context?query=${encodeURIComponent(normalized)}&lang=${lang}`,
    );
  }

  async executeAI(request: TwinEyeAIRequest): Promise<any> {
    if (!request.prompt?.trim() || request.prompt.length > 12000) {
      throw new Error('TWIN_EYE_PROMPT_INVALID');
    }
    return apiPost('/api/twin-eye/ai/execute', {
      task: 'general',
      mode: 'single',
      use_mytwin_context: true,
      lang: 'ar',
      ...request,
    });
  }

  async listConsents(): Promise<{ consents: Array<Record<string, unknown>> }> {
    return apiGet('/api/consent');
  }

  async updateConsent(
    scope: TwinEyeConsentScope,
    granted: boolean,
    expiresInDays = 30,
  ): Promise<any> {
    if (!Number.isInteger(expiresInDays) || expiresInDays < 1 || expiresInDays > 30) {
      throw new Error('TWIN_EYE_CONSENT_EXPIRY_INVALID');
    }

    // Server persistence is authoritative. Never activate a sensor before it succeeds.
    const result = await apiPost('/api/consent', {
      scope,
      granted,
      expires_in_days: expiresInDays,
    });

    if (scope === 'activity') {
      await presenceBridge.applyActivityConsent(granted);
    }
    return result;
  }

  /**
   * Call only after the user explicitly confirms that this summary should
   * become part of MyTwin's long-term memory. Raw media is never accepted.
   */
  async rememberUserApprovedEvent(event: TwinEyeMemoryEvent): Promise<any> {
    if (!event.summary?.trim() || event.summary.length > 500) {
      throw new Error('TWIN_EYE_MEMORY_SUMMARY_INVALID');
    }
    return apiPost('/api/twin-eye/memory/events', {
      ...event,
      remember: true,
    });
  }
}

export const twinEyeIntegrationService = new TwinEyeIntegrationService();
