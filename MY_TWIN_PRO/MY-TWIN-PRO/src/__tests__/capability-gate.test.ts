jest.mock('../services/SubscriptionService', () => ({
  subscriptionService: { hasCapability: jest.fn() },
}));

jest.mock('../services/ExplorerPassBridge', () => ({
  explorerPassBridge: { isPassActive: jest.fn() },
}));

import { subscriptionService } from '../services/SubscriptionService';
import { explorerPassBridge } from '../services/ExplorerPassBridge';
import { capabilityGate } from '../services/CapabilityGate';

describe('CapabilityGate server entitlement mapping', () => {
  beforeEach(() => jest.clearAllMocks());

  it('maps client feature aliases to canonical server capabilities', () => {
    (subscriptionService.hasCapability as jest.Mock).mockReturnValue(true);
    expect(capabilityGate.isCapabilityAvailable('dream')).toBe(true);
    expect(subscriptionService.hasCapability).toHaveBeenCalledWith('dreams');
    expect(capabilityGate.isCapabilityAvailable('image_lab')).toBe(true);
    expect(subscriptionService.hasCapability).toHaveBeenCalledWith('vision');
    expect(capabilityGate.isCapabilityAvailable('life_coach')).toBe(true);
    expect(subscriptionService.hasCapability).toHaveBeenCalledWith('coach');
  });

  it('does not bypass a denied entitlement unless a server-issued pass is active', () => {
    (subscriptionService.hasCapability as jest.Mock).mockReturnValue(false);
    (explorerPassBridge.isPassActive as jest.Mock).mockReturnValue(false);
    expect(capabilityGate.isCapabilityAvailable('proactive')).toBe(false);
    (explorerPassBridge.isPassActive as jest.Mock).mockReturnValue(true);
    expect(capabilityGate.isCapabilityAvailable('proactive')).toBe(true);
  });
});
