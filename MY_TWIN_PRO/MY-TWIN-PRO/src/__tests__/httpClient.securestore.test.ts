jest.mock('expo-secure-store', () => ({
  AFTER_FIRST_UNLOCK: 1,
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
  getItemAsync: jest.fn(),
}));

jest.mock('../../lib/apiConfig', () => ({
  API_BASE_URL: 'https://example.invalid',
}));

import * as SecureStore from 'expo-secure-store';
import { removeToken, setRefreshToken, setToken } from '../../lib/httpClient';

describe('secure token persistence fails closed', () => {
  beforeEach(() => jest.clearAllMocks());

  it('rejects when the access token cannot be stored securely', async () => {
    (SecureStore.setItemAsync as jest.Mock).mockRejectedValueOnce(
      new Error('secure storage unavailable'),
    );

    await expect(setToken('access-token')).rejects.toThrow('secure storage unavailable');
  });

  it('rejects when the refresh token cannot be stored securely', async () => {
    (SecureStore.setItemAsync as jest.Mock).mockRejectedValueOnce(
      new Error('secure storage unavailable'),
    );

    await expect(setRefreshToken('refresh-token')).rejects.toThrow('secure storage unavailable');
  });

  it('attempts to remove both tokens even if one secure deletion fails', async () => {
    (SecureStore.deleteItemAsync as jest.Mock)
      .mockRejectedValueOnce(new Error('keychain failure'))
      .mockResolvedValueOnce(undefined);

    await expect(removeToken()).resolves.toBeUndefined();
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledTimes(2);
  });
});
