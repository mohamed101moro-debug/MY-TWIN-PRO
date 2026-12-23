/** AuthService — secure token persistence, account-scoped state hydration and session recovery. */
import { apiPost, apiGet, setToken, setRefreshToken, removeToken, getStoredToken } from '../../lib/httpClient';
import { googleLogin } from '../../lib/auth';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useTwinCoreStore, useCreditsStore, useConversationStore, useRelationshipStore, useAwarenessStore } from '../../store/useTwinStore';

const KEYS = { USER: 'mytwin-user', LAST_SESSION: 'mytwin-last-session' };

export interface AuthResult {
  token?: string; user_id: string; onboarded: boolean;
  twin_name?: string; isNewUser: boolean; requires_email_confirmation?: boolean;
  requires_account_restore?: boolean; deletion_date?: string;
}
export interface SessionRestoreResult {
  canRestore: boolean; token?: string; user_id?: string; reason?: string;
  deletion_date?: string;
}

function resetAccountState(): void {
  useTwinCoreStore.getState().reset();
  useCreditsStore.getState().setTier('free');
  useCreditsStore.getState().resetDaily();
  useConversationStore.getState().clearHistory();
  useRelationshipStore.getState().reset();
  useAwarenessStore.getState().reset();
}

async function hydrateAccountState(userId: string): Promise<void> {
  const core = useTwinCoreStore.getState();
  const accountChanged = core.userId !== userId;
  if (accountChanged) resetAccountState();
  useTwinCoreStore.getState().setAuth(userId);
  try {
    const status = await apiGet('/api/billing/status');
    const tier = status?.tier || 'free';
    useTwinCoreStore.getState().setTier(tier as any);
    useCreditsStore.getState().setTier(tier as any);
  } catch {
    if (accountChanged) {
      useTwinCoreStore.getState().setTier('free');
      useCreditsStore.getState().setTier('free');
    }
  }
}

async function persistSession(token: string, userId: string, refreshToken?: string): Promise<void> {
  try {
    await setToken(token);
    if (refreshToken) await setRefreshToken(refreshToken);
    await AsyncStorage.setItem(KEYS.USER, userId);
    await hydrateAccountState(userId);
  } catch (error) {
    // A session is not committed unless its credentials are safely persisted.
    await removeToken();
    try { await AsyncStorage.multiRemove([KEYS.USER, KEYS.LAST_SESSION]); } catch {}
    throw error;
  }
}

export class AuthService {
  async login(email: string, password: string): Promise<AuthResult> {
    const data = await apiPost('/api/auth/login', { email: email.trim(), password });
    if (data?.restore_required && data?.token && data?.user_id) {
      try {
        await removeToken();
        await setToken(data.token);
        if (data.refresh_token) await setRefreshToken(data.refresh_token);
        await AsyncStorage.setItem(KEYS.USER, data.user_id);
        resetAccountState();
      } catch (error) {
        await removeToken();
        try { await AsyncStorage.multiRemove([KEYS.USER, KEYS.LAST_SESSION]); } catch {}
        throw error;
      }
      return {
        token: data.token,
        user_id: data.user_id,
        onboarded: false,
        isNewUser: false,
        requires_account_restore: true,
        deletion_date: data.deletion_date,
      };
    }
    if (data?.token && data?.user_id) {
      await persistSession(data.token, data.user_id, data.refresh_token);
      return { token: data.token, user_id: data.user_id, onboarded: !!data.onboarded, isNewUser: !data.onboarded };
    }
    throw new Error(data?.message || 'بيانات الدخول غير صحيحة.');
  }

  async signup(email: string, password: string, twinName: string = 'توأمك', lang: string = 'ar'): Promise<AuthResult> {
    const data = await apiPost('/api/auth/signup', { email: email.trim(), password, twin_name: twinName, lang });
    if (data?.status === 'pending' && data?.requires_email_confirmation && data?.user_id) {
      return { user_id: data.user_id, onboarded: false, twin_name: twinName, isNewUser: true, requires_email_confirmation: true };
    }
    if (data?.token && data?.user_id) {
      await persistSession(data.token, data.user_id, data.refresh_token);
      return { token: data.token, user_id: data.user_id, onboarded: !!data.onboarded, twin_name: twinName, isNewUser: true };
    }
    throw new Error(data?.message || 'تعذر إنشاء الحساب. حاول مرة أخرى.');
  }

  async loginWithGoogle(lang: string = 'ar'): Promise<AuthResult> {
    const data = await googleLogin(lang);
    if (data?.token && data?.user_id) {
      await persistSession(data.token, data.user_id, data.refresh_token);
      return { token: data.token, user_id: data.user_id, onboarded: !!data.onboarded, isNewUser: !data.onboarded };
    }
    throw new Error(data?.message || 'تعذر تسجيل الدخول بـ Google. حاول مرة أخرى.');
  }

  async forgotPassword(email: string): Promise<string> {
    try {
      const data = await apiPost('/api/auth/forgot-password', { email: email.trim() });
      return data?.message || 'إذا كان البريد مسجلًا، فستصلك رسالة لاستعادة الوصول.';
    } catch {
      return 'إذا كان البريد مسجلًا، فستصلك رسالة لاستعادة الوصول.';
    }
  }

  async logout(): Promise<void> {
    await removeToken();
    await AsyncStorage.multiRemove([KEYS.USER, KEYS.LAST_SESSION]).catch(() => {});
    resetAccountState();
  }

  async getUserId(): Promise<string | null> { return AsyncStorage.getItem(KEYS.USER); }

  async isAuthenticated(): Promise<boolean> {
    const token = await this.getToken();
    return !!token;
  }

  async getToken(): Promise<string | null> {
    try { return await getStoredToken(); } catch { return null; }
  }

  async checkSessionRestore(): Promise<SessionRestoreResult> {
    const token = await this.getToken();
    const userId = await AsyncStorage.getItem(KEYS.USER);
    if (!token || !userId) {
      await removeToken();
      await AsyncStorage.removeItem(KEYS.USER).catch(() => {});
      resetAccountState();
      return { canRestore: false, reason: 'no_session' };
    }
    try {
      const data = await apiGet(`/api/auth/verify-token?user_id=${encodeURIComponent(userId)}`);
      if (data?.valid === true) {
        await hydrateAccountState(userId);
        return { canRestore: true, token: await this.getToken() || token, user_id: userId };
      }
    } catch (error: any) {
      const message = String(error?.message || error).toLowerCase();
      const status = Number(error?.status);
      // Infrastructure, throttling, and transient upstream failures must not
      // erase a valid local session. Only explicit auth rejection invalidates it.
      if (
        (status >= 500 && status <= 599) ||
        status === 408 || status === 425 || status === 429 ||
        message.includes('network') ||
        message.includes('timeout') ||
        message.includes('fetch failed') ||
        message.includes('انتهت مهلة الاتصال') ||
        message.includes('لا يوجد اتصال') ||
        /http 5\d\d/.test(message)
      ) {
        return { canRestore: false, reason: 'temporarily_unavailable' };
      }
      if (status === 403) {
        try {
          const pending = await apiGet('/api/auth/pending-deletion');
          if (pending?.pending === true && pending?.restore_possible === true) {
            return {
              canRestore: false,
              reason: 'pending_deletion',
              user_id: pending.user_id || userId,
              deletion_date: pending.deletion_date,
            };
          }
        } catch (pendingError: any) {
          const pendingStatus = Number(pendingError?.status);
          const pendingMessage = String(pendingError?.message || pendingError).toLowerCase();
          if (
            (pendingStatus >= 500 && pendingStatus <= 599) ||
            pendingStatus === 408 || pendingStatus === 425 || pendingStatus === 429 ||
            pendingMessage.includes('network') || pendingMessage.includes('timeout') ||
            pendingMessage.includes('fetch failed')
          ) {
            return { canRestore: false, reason: 'temporarily_unavailable' };
          }
        }
      }
    }
    await removeToken();
    await AsyncStorage.multiRemove([KEYS.USER, KEYS.LAST_SESSION]).catch(() => {});
    resetAccountState();
    return { canRestore: false, reason: 'invalid_session' };
  }

  async restorePendingAccount(): Promise<string> {
    const token = await this.getToken();
    const userId = await AsyncStorage.getItem(KEYS.USER);
    if (!token || !userId) throw new Error('PENDING_RESTORE_SESSION_MISSING');
    await apiPost('/api/account/restore', {});
    await hydrateAccountState(userId);
    return userId;
  }

  async saveLastSession(sessionId: string): Promise<void> {
    await AsyncStorage.setItem(KEYS.LAST_SESSION, sessionId).catch(() => {});
  }
}
export const authService = new AuthService();
