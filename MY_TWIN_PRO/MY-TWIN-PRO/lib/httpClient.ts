/**
 * httpClient.ts – SoulSync MyTwin AI
 * عميل HTTP متكامل مع timeout + retry + streaming
 */

import * as SecureStore from 'expo-secure-store';
import { API_BASE_URL } from './apiConfig';

const BASE_URL = API_BASE_URL;

// ================================================================
// الإعدادات
// ================================================================
const TIMEOUT_MS       = 12000; // 12 ثانية - يكفي لـ Railway cold start
const RETRY_COUNT      = 2;
const RETRY_DELAY_MS   = 800;
const TOKEN_KEY        = 'mytwin-secure-token';
const REFRESH_TOKEN_KEY = 'mytwin-refresh-token';

// ================================================================
// إدارة الـ Token
// ================================================================
export async function setToken(token: string): Promise<void> {
  if (!token) throw new Error('ACCESS_TOKEN_REQUIRED');
  await SecureStore.setItemAsync(TOKEN_KEY, token, { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK });
}

export async function setRefreshToken(token: string): Promise<void> {
  if (!token) throw new Error('REFRESH_TOKEN_REQUIRED');
  await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, token, { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK });
}

export async function getStoredRefreshToken(): Promise<string | null> {
  try { return await SecureStore.getItemAsync(REFRESH_TOKEN_KEY); }
  catch { return null; }
}

export async function removeToken(): Promise<void> {
  const results = await Promise.allSettled([
    SecureStore.deleteItemAsync(TOKEN_KEY),
    SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY),
  ]);
  if (results.some(result => result.status === 'rejected')) {
    console.warn('[HTTP] removeToken could not clear all secure entries');
  }
}

export async function getStoredToken(): Promise<string | null> {
  try { return await SecureStore.getItemAsync(TOKEN_KEY); }
  catch { return null; }
}

// ================================================================
// fetch مع timeout حقيقي
// ================================================================
async function fetchWithTimeout(
  url: string,
  options: RequestInit,
  timeoutMs: number
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
    });
    return response;
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      throw new Error('TIMEOUT');
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

async function refreshSession(): Promise<string | null> {
  const refreshToken = await getStoredRefreshToken();
  if (!refreshToken) return null;
  try {
    const response = await fetchWithTimeout(
      `${BASE_URL}/api/auth/refresh`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      },
      10000,
    );
    if (response.status === 400 || response.status === 401) {
      await removeToken();
      return null;
    }
    if (!response.ok) return null;
    const data = await response.json();
    if (!data?.token) return null;
    try {
      await setToken(data.token);
      if (data.refresh_token) await setRefreshToken(data.refresh_token);
    } catch {
      await removeToken();
      return null;
    }
    return data.token;
  } catch {
    return null;
  }
}

// ================================================================
// استخراج رسالة الخطأ بأمان
// ================================================================
function extractErrorMessage(e: unknown): string {
  if (typeof e === 'string') return e;
  if (e instanceof Error) return e.message;
  if (e && typeof e === 'object') {
    const o = e as Record<string, unknown>;
    for (const k of ['message', 'detail', 'error']) {
      if (typeof o[k] === 'string') return o[k] as string;
    }
  }
  return 'Unknown error';
}

// ================================================================
// طبيعة الخطأ وهل يستحق الـ retry
// ================================================================
function isRetryable(error: unknown): boolean {
  const msg = extractErrorMessage(error).toLowerCase();
  // لا نعيد المحاولة على أخطاء المصادقة والمدخلات
  if (msg.includes('401') || msg.includes('403') ||
      msg.includes('400') || msg.includes('404')) return false;
  return true;
}

// ================================================================
// الدالة الأساسية
// ================================================================
async function request(
  endpoint: string,
  options: RequestInit = {},
  retries = RETRY_COUNT,
  timeoutMs = TIMEOUT_MS,
): Promise<any> {
  let token = await getStoredToken();
  let refreshed = false;
  const url = `${BASE_URL}${endpoint}`;
  const method = String(options.method || 'GET').toUpperCase();
  // Never automatically replay a write: the server may have committed it
  // before a network timeout or connection reset reached the client.
  const maxRetries = ['GET', 'HEAD', 'OPTIONS'].includes(method) ? retries : 0;
  let lastError: unknown;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    try {
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        ...(options.headers as Record<string, string>),
      };
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const response = await fetchWithTimeout(url, { ...options, headers }, timeoutMs);

      // Refresh exactly once after an authenticated 401; never replay login/signup.
      const authEntryPoint = ['/api/auth/login', '/api/auth/signup', '/api/auth/refresh', '/api/auth/forgot-password'].includes(endpoint);
      if (response.status === 401 && token && !refreshed && !authEntryPoint) {
        const freshToken = await refreshSession();
        if (freshToken) {
          token = freshToken;
          refreshed = true;
          // Authentication retry is safe after a 401 and must not consume
          // the normal retry budget (which is zero for write methods).
          attempt -= 1;
          continue;
        }
      }

      // ── معالجة استجابة غير ناجحة ─────────────────────────
      if (!response.ok) {
        // استخراج تفاصيل الخطأ من الـ body
        let errMsg = `HTTP ${response.status}`;
        try {
          const errBody = await response.json();
          errMsg = errBody?.detail || errBody?.message || errBody?.error || errMsg;
        } catch {}
        const requestError = new Error(errMsg) as Error & { status?: number; endpoint?: string };
        requestError.status = response.status;
        requestError.endpoint = endpoint;
        throw requestError;
      }

      // ── استجابة ناجحة ────────────────────────────────────
      const contentType = response.headers.get('content-type') ?? '';
      if (contentType.includes('text/html')) {
        throw new Error('عنوان API أعاد صفحة الويب بدلاً من JSON. تحقق من نشر Backend على نفس العنوان.');
      }
      if (contentType.includes('application/json')) {
        return await response.json();
      }
      return await response.text();

    } catch (err: unknown) {
      lastError = err;
      const msg = extractErrorMessage(err);

      // timeout
      if (msg === 'TIMEOUT') {
        console.warn(`[HTTP] Timeout on attempt ${attempt + 1}: ${endpoint}`);
        if (attempt < maxRetries) {
          await new Promise(r => setTimeout(r, RETRY_DELAY_MS * (attempt + 1)));
          continue;
        }
        throw new Error(
          'انتهت مهلة الاتصال. تأكد من اتصالك بالإنترنت وحاول مجدداً.'
        );
      }

      // خطأ شبكة
      const isNetworkErr =
        msg.includes('Network request failed') ||
        msg.includes('Failed to fetch')        ||
        msg.includes('fetch failed')           ||
        msg.includes('network');

      if (isNetworkErr) {
        console.warn(`[HTTP] Network error attempt ${attempt + 1}: ${endpoint}`);
        if (attempt < maxRetries) {
          await new Promise(r => setTimeout(r, RETRY_DELAY_MS * (attempt + 1)));
          continue;
        }
        throw new Error('لا يوجد اتصال بالإنترنت. تحقق من شبكتك وحاول مجدداً.');
      }

      // خطأ لا يستحق retry
      if (!isRetryable(err)) throw err;

      // retry عادي
      if (attempt < maxRetries) {
        console.warn(`[HTTP] Retrying (${attempt + 1}/${retries}): ${endpoint}`);
        await new Promise(r => setTimeout(r, RETRY_DELAY_MS * (attempt + 1)));
        continue;
      }

      throw err;
    }
  }

  throw lastError ?? new Error('Request failed');
}

// ================================================================
// دوال عامة
// ================================================================
export async function apiPost(
  endpoint: string,
  data: any = {},
  timeoutMs = TIMEOUT_MS,
): Promise<any> {
  return request(endpoint, { method: 'POST', body: JSON.stringify(data) }, RETRY_COUNT, timeoutMs);
}

export async function apiPostWithHeaders(
  endpoint: string,
  data: any = {},
  headers: Record<string, string> = {},
  timeoutMs = TIMEOUT_MS,
): Promise<any> {
  return request(
    endpoint,
    { method: 'POST', body: JSON.stringify(data), headers },
    RETRY_COUNT,
    timeoutMs,
  );
}

export async function apiGet(
  endpoint: string,
  timeoutMs = TIMEOUT_MS,
): Promise<any> {
  return request(endpoint, { method: 'GET' }, RETRY_COUNT, timeoutMs);
}

export async function apiDelete(
  endpoint: string,
  timeoutMs = TIMEOUT_MS,
): Promise<any> {
  return request(endpoint, { method: 'DELETE' }, RETRY_COUNT, timeoutMs);
}

export async function apiPut(
  endpoint: string,
  data: any = {},
  timeoutMs = TIMEOUT_MS,
): Promise<any> {
  return request(endpoint, { method: 'PUT', body: JSON.stringify(data) }, RETRY_COUNT, timeoutMs);
}

// ================================================================
// streaming للمحادثة الحية
// ================================================================
export async function apiStream(
  endpoint: string,
  data: any = {},
  onChunk: (text: string) => void,
  onDone: () => void,
  onError: (err: string) => void,
): Promise<void> {
  const token = await getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'Accept': 'text/event-stream',
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30000); // 30 ثانية للـ streaming

  try {
    const response = await fetch(`${BASE_URL}${endpoint}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(data),
      signal: controller.signal,
    });

    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    if (!response.body) throw new Error('No response body');

    const reader  = response.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunk = decoder.decode(value, { stream: true });
      const lines = chunk.split('\n');

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const raw = line.slice(6).trim();
        if (raw === '[DONE]') { onDone(); return; }
        try {
          const parsed = JSON.parse(raw);
          const text = parsed?.choices?.[0]?.delta?.content
            || parsed?.text
            || parsed?.reply
            || '';
          if (text) onChunk(text);
        } catch {}
      }
    }
    onDone();
  } catch (err: any) {
    clearTimeout(timer);
    if (err?.name === 'AbortError') {
      onError('انتهت مهلة الاتصال');
    } else {
      onError(extractErrorMessage(err));
    }
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Multipart upload helper.
 * Content-Type is intentionally omitted so fetch supplies the multipart boundary.
 * Uploads are never automatically retried: a timeout may occur after the server
 * has persisted the object, and replaying the request could create duplicates.
 */
export async function apiUpload(
  endpoint: string,
  file: { uri: string; name: string; type: string },
  timeoutMs = 60000,
): Promise<any> {
  let token = await getStoredToken();
  if (!token) throw new Error('AUTHENTICATION_REQUIRED');

  const buildForm = () => {
    const form = new FormData();
    form.append('file', {
      uri: file.uri,
      name: file.name,
      type: file.type || 'application/octet-stream',
    } as any);
    return form;
  };

  const send = (accessToken: string) => fetchWithTimeout(
    `${BASE_URL}${endpoint}`,
    {
      method: 'POST',
      headers: { Authorization: `Bearer ${accessToken}` },
      body: buildForm(),
    },
    timeoutMs,
  );

  try {
    let response = await send(token);
    if (response.status === 401) {
      const freshToken = await refreshSession();
      if (freshToken) {
        token = freshToken;
        response = await send(token);
      }
    }
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try {
        const payload = await response.json();
        message = payload?.detail || payload?.message || message;
      } catch {}
      throw new Error(message);
    }
    return await response.json();
  } catch (error: any) {
    if (error?.name === 'AbortError' || error?.message === 'TIMEOUT') {
      throw new Error('UPLOAD_TIMEOUT_CHECK_FILE_LIST_BEFORE_RETRY');
    }
    throw error;
  }
}
