import { apiGet, apiPost, apiPostWithHeaders } from '../../lib/httpClient';
import { presenceBridge } from '../core/PresenceBridge';
import { EventBus } from '../core/EventBus';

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

export interface TwinEyeTaskStep {
  step_key: string;
  tool_name: string;
  message: string;
  depends_on?: string[];
}

export interface TwinEyePerceptionSnapshot {
  steps?: number;
  battery?: number;
  walking?: boolean;
  night?: boolean;
  audio_level?: number;
  face_detected?: boolean;
  weather?: string;
  calendar_next_title?: string;
  calendar_next_min?: number;
  latitude?: number;
  longitude?: number;
  place?: string;
  vision_summary?: string;
}

class TwinEyeIntegrationService {
  async getMyTwinContext(query: string, lang: 'ar' | 'en' = 'ar'): Promise<any> {
    const normalized = query.trim();
    if (!normalized || normalized.length > 2000) {
      throw new Error('MYTWIN_CONTEXT_QUERY_INVALID');
    }
    return apiPost('/api/twin-eye/context', { query: normalized, lang });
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


  async getAIModelCatalog(task: TwinEyeTask = 'general'): Promise<any> {
    return apiGet(`/api/twin-eye/ai/catalog?task=${task}`);
  }

  async createTaskRun(
    title: string,
    steps: TwinEyeTaskStep[],
    idempotencyKey: string,
  ): Promise<any> {
    if (!title.trim() || title.length > 180 || !Array.isArray(steps) || steps.length < 1 || steps.length > 32) {
      throw new Error('TWIN_EYE_TASK_PLAN_INVALID');
    }
    if (idempotencyKey.length < 8 || idempotencyKey.length > 128) {
      throw new Error('TWIN_EYE_IDEMPOTENCY_KEY_INVALID');
    }
    return apiPostWithHeaders(
      '/api/agent/runs',
      { title, steps },
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  async getTaskRun(runId: string): Promise<any> {
    return apiGet(`/api/agent/runs/${encodeURIComponent(runId)}`);
  }

  async advanceTaskRun(runId: string): Promise<any> {
    return apiPost(`/api/agent/runs/${encodeURIComponent(runId)}/advance`, {});
  }

  async cancelTaskRun(runId: string): Promise<any> {
    return apiPost(`/api/agent/runs/${encodeURIComponent(runId)}/cancel`, {});
  }

  async listPendingApprovals(): Promise<any> {
    return apiGet('/api/agent/approvals');
  }

  async approveAction(approvalId: string): Promise<any> {
    return apiPost(`/api/agent/approvals/${encodeURIComponent(approvalId)}/approve`, {});
  }

  async denyAction(approvalId: string): Promise<any> {
    return apiPost(`/api/agent/approvals/${encodeURIComponent(approvalId)}/deny`, {});
  }

  async submitPerceptionSnapshot(snapshot: TwinEyePerceptionSnapshot): Promise<any> {
    // The backend independently verifies each sensor's active consent.
    return apiPost('/api/perception/snapshot', snapshot);
  }

  async listConsents(): Promise<{ consents: Array<Record<string, unknown>> }> {
    return apiGet('/api/consent');
  }

  async getActiveConsents(): Promise<TwinEyeConsentScope[]> {
    try {
      const response = await this.listConsents();
      const now = Date.now();
      const active = (response?.consents || []).filter((item) => {
        const expiry = typeof item.expires_at === 'string' ? Date.parse(item.expires_at) : 0;
        return item.granted === true && Number.isFinite(expiry) && expiry > now;
      });
      const activity = active.find((item) => item.scope === 'activity');
      await presenceBridge.applyActivityConsent(
        Boolean(activity),
        typeof activity?.expires_at === 'string' ? activity.expires_at : undefined,
      );
      return active.map((item) => item.scope).filter(
        (scope): scope is TwinEyeConsentScope =>
          ['camera', 'microphone', 'screen', 'location', 'calendar', 'activity'].includes(String(scope)),
      );
    } catch (error) {
      // A failed consent lookup must never leave local activity sensors enabled.
      await presenceBridge.applyActivityConsent(false);
      throw error;
    }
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
      await presenceBridge.applyActivityConsent(
        granted,
        typeof result?.consent?.expires_at === 'string' ? result.consent.expires_at : undefined,
      );
    }
    if (scope === 'microphone' && !granted) {
      EventBus.emit('MICROPHONE_CONSENT_REVOKED', {});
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
