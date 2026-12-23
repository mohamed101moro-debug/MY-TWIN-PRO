import { explorerPassBridge } from '../services/ExplorerPassBridge';

describe('Explorer Pass server grant projection', () => {
  afterEach(() => {
    explorerPassBridge.deactivatePass();
  });

  it('rejects missing, malformed, and expired server expiries', () => {
    expect(explorerPassBridge.acceptServerGrant('', 'general')).toBe(false);
    expect(explorerPassBridge.acceptServerGrant('not-a-date', 'general')).toBe(false);
    expect(explorerPassBridge.acceptServerGrant(new Date(Date.now() - 1000).toISOString(), 'general')).toBe(false);
    expect(explorerPassBridge.isPassActive()).toBe(false);
  });

  it('projects a future expiry returned by the backend', () => {
    const expiresAt = new Date(Date.now() + 60_000).toISOString();
    expect(explorerPassBridge.acceptServerGrant(expiresAt, 'general')).toBe(true);
    expect(explorerPassBridge.isPassActive()).toBe(true);
    expect(explorerPassBridge.getRemainingMinutes()).toBeGreaterThan(0);
  });
});
