jest.mock('../../lib/httpClient', () => ({
  apiPost: jest.fn(),
  apiGet: jest.fn(),
  setToken: jest.fn(),
  setRefreshToken: jest.fn(),
  removeToken: jest.fn(),
  getStoredToken: jest.fn(),
}));

jest.mock('../../lib/auth', () => ({ googleLogin: jest.fn() }));

jest.mock('@react-native-async-storage/async-storage', () => ({
  __esModule: true,
  default: {
    getItem: jest.fn(),
    setItem: jest.fn(),
    removeItem: jest.fn(),
    multiRemove: jest.fn(),
  },
}));

const reset = jest.fn();
const setTier = jest.fn();
const resetDaily = jest.fn();
const clearHistory = jest.fn();
const resetRelationship = jest.fn();
const resetAwareness = jest.fn();

jest.mock('../../store/useTwinStore', () => ({
  useTwinCoreStore: { getState: () => ({ userId: 'user-a', reset, setAuth: jest.fn(), setTier }) },
  useCreditsStore: { getState: () => ({ setTier, resetDaily }) },
  useCapabilityStore: { getState: () => ({ reset }) },
  useConversationStore: { getState: () => ({ clearHistory }) },
  useRelationshipStore: { getState: () => ({ reset: resetRelationship }) },
  useAwarenessStore: { getState: () => ({ reset: resetAwareness }) },
}));

import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiGet, getStoredToken, removeToken } from '../../lib/httpClient';
import { authService } from '../services/authService';

describe('session restoration under transient infrastructure failures', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (getStoredToken as jest.Mock).mockResolvedValue('valid-access-token');
    (AsyncStorage.getItem as jest.Mock).mockResolvedValue('user-a');
  });

  it.each([408, 425, 429, 500, 502, 503, 504])(
    'preserves local credentials when the server returns %i',
    async (status) => {
      const error = new Error('temporary backend failure') as Error & { status: number };
      error.status = status;
      (apiGet as jest.Mock).mockRejectedValue(error);

      await expect(authService.checkSessionRestore()).resolves.toEqual({
        canRestore: false,
        reason: 'temporarily_unavailable',
      });
      expect(removeToken).not.toHaveBeenCalled();
      expect(AsyncStorage.multiRemove).not.toHaveBeenCalled();
      expect(reset).not.toHaveBeenCalled();
      expect(resetRelationship).not.toHaveBeenCalled();
      expect(resetAwareness).not.toHaveBeenCalled();
    },
  );
});
