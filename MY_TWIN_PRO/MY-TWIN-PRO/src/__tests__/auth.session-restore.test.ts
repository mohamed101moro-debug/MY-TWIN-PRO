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

const mockReset = jest.fn();
const mockSetTier = jest.fn();
const mockResetDaily = jest.fn();
const mockClearHistory = jest.fn();
const mockResetRelationship = jest.fn();
const mockResetAwareness = jest.fn();

jest.mock('../../store/useTwinStore', () => ({
  useTwinCoreStore: { getState: () => ({ userId: 'user-a', mockReset, setAuth: jest.fn(), mockSetTier }) },
  useCreditsStore: { getState: () => ({ mockSetTier, mockResetDaily }) },
  useConversationStore: { getState: () => ({ mockClearHistory }) },
  useRelationshipStore: { getState: () => ({ mockReset: mockResetRelationship }) },
  useAwarenessStore: { getState: () => ({ mockReset: mockResetAwareness }) },
}));

import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiGet, apiPost, setToken, getStoredToken, removeToken } from '../../lib/httpClient';
import { authService } from '../services/authService';

describe('session restoration under transient infrastructure failures', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (getStoredToken as jest.Mock).mockResolvedValue('valid-access-token');
    (AsyncStorage.getItem as jest.Mock).mockResolvedValue('user-a');
  });

  it('does not persist a local user when secure token storage fails', async () => {
    (apiPost as jest.Mock).mockResolvedValue({
      token: 'access-token',
      refresh_token: 'refresh-token',
      user_id: 'user-a',
      onboarded: true,
    });
    (setToken as jest.Mock).mockRejectedValue(new Error('secure storage unavailable'));

    await expect(authService.login('user@example.com', 'password'))
      .rejects.toThrow('secure storage unavailable');

    expect(AsyncStorage.setItem).not.toHaveBeenCalled();
    expect(removeToken).toHaveBeenCalled();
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
      expect(mockReset).not.toHaveBeenCalled();
      expect(mockResetRelationship).not.toHaveBeenCalled();
      expect(mockResetAwareness).not.toHaveBeenCalled();
    },
  );
});
