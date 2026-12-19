jest.mock('../services/EconomyEngine', () => ({
  economyEngine: {
    claimCapabilityAd: jest.fn(),
  },
}));

import { economyEngine } from '../services/EconomyEngine';
import { explorerPassBridge } from '../services/ExplorerPassBridge';

describe('Explorer Pass authorization', () => {
  afterEach(() => {
    explorerPassBridge.deactivatePass();
    jest.clearAllMocks();
  });

  it('does not create a local entitlement when the server rejects a reward', async () => {
    (economyEngine.claimCapabilityAd as jest.Mock).mockResolvedValue({
      success: false,
      livingMessage: 'Rewards are disabled',
    });

    await expect(explorerPassBridge.activatePass('user-a')).resolves.toBe(false);
    expect(explorerPassBridge.isPassActive()).toBe(false);
  });

  it('activates only the expiry returned by the server', async () => {
    const expiresAt = new Date(Date.now() + 60_000).toISOString();
    (economyEngine.claimCapabilityAd as jest.Mock).mockResolvedValue({
      success: true,
      expiresAt,
    });

    await expect(explorerPassBridge.activatePass('user-a')).resolves.toBe(true);
    expect(explorerPassBridge.isPassActive()).toBe(true);
    expect(explorerPassBridge.getRemainingMinutes()).toBeGreaterThan(0);
  });
});
