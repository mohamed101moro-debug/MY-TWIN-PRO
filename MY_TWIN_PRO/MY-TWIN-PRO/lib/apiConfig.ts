/**
 * Single source of truth for the public MyTwin API origin.
 * Expo inlines EXPO_PUBLIC_* variables at build time; the fallback is the
 * production Railway domain registered for this repository's backend service.
 */
const configuredApiUrl =
  typeof process !== 'undefined' && process.env?.EXPO_PUBLIC_API_URL
    ? process.env.EXPO_PUBLIC_API_URL
    : 'https://my-twin-pro-production.up.railway.app';

export const API_BASE_URL = configuredApiUrl.replace(/\/+$/, '');
export const API_WS_URL = API_BASE_URL
  .replace(/^https:/i, 'wss:')
  .replace(/^http:/i, 'ws:');
