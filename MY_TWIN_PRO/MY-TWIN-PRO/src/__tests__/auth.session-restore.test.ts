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
  useTwinCoreStore: { getState: () => ({ userId: 'user-a', reset: mockReset, setAuth: jest.fn(), setTier: mockSetTier }) },
  useCreditsStore: { getState: () => ({ setTier: mockSetTier, resetDaily: mockResetDaily }) },
  useConversationStore: { getState: () => ({ clearHistory: mockClearHistory }) },
  useRelationshipStore: { getState: () => ({ reset: mockResetRelationship }) },
  useAwarenessStore: { getState: () => ({ reset: mockResetAwareness }) },
}));

import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiGet, apiPost, setToken, getStoredToken, removeToken } from '../../lib/httpClient';
import { authService } from '../services/authService';

describe('session restoration under transient infrastructure failures', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (setToken as jest.Mock).mockResolvedValue(undefined);
    (getStoredToken as jest.Mock).mockResolvedValue('valid-access-token');
    (AsyncStorage.getItem as jest.Mock).mockResolvedValue('user-a');
    (AsyncStorage.multiRemove as jest.Mock).mockResolvedValue(undefined);
    (AsyncStorage.setItem as jest.Mock).mockResolvedValue(undefined);
    (setToken as jest.Mock).mockResolvedValue(undefined);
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

  it('stores a pending-deletion login only for the explicit restore flow', async () => {
    (apiPost as jest.Mock).mockResolvedValue({
      token: 'pending-access-token',
      refresh_token: 'pending-refresh-token',
      user_id: 'user-a',
      restore_required: true,
      deletion_date: '2027-01-20T00:00:00Z',
    });

    const result = await authService.login('user@example.com', 'password');

    expect(result.requires_account_restore).toBe(true);
    expect(setToken).toHaveBeenCalledWith('pending-access-token');
    expect(AsyncStorage.setItem).toHaveBeenCalledWith('mytwin-user', 'user-a');
    expect(apiGet).not.toHaveBeenCalled();
  });

  it('keeps a pending-deletion session available for explicit restoration', async () => {
    const forbidden = new Error('account is pending deletion') as Error & { status: number };
    forbidden.status = 403;
    (apiGet as jest.Mock)
      .mockRejectedValueOnce(forbidden)
      .mockResolvedValueOnce({
        pending: true,
        restore_possible: true,
        user_id: 'user-a',
        deletion_date: '2027-01-20T00:00:00Z',
      });

    await expect(authService.checkSessionRestore()).resolves.toEqual({
      canRestore: false,
      reason: 'pending_deletion',
      user_id: 'user-a',
      deletion_date: '2027-01-20T00:00:00Z',
    });
    expect(removeToken).not.toHaveBeenCalled();
    expect(AsyncStorage.multiRemove).not.toHaveBeenCalled();
  });

  it('restores a pending account before hydrating its active state', async () => {
    (apiPost as jest.Mock).mockResolvedValue({ status: 'active' });
    (apiGet as jest.Mock).mockResolvedValue({ tier: 'free' });

    await expect(authService.restorePendingAccount()).resolves.toBe('user-a');
    expect(apiPost).toHaveBeenCalledWith('/api/account/restore', {});
    expect(mockSetTier).toHaveBeenCalledWith('free');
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
