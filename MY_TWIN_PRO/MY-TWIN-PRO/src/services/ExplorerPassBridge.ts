/** ExplorerPassBridge — client projection of server-authorized temporary passes. */
import { EventBus } from '../core/EventBus';
import { economyEngine } from './EconomyEngine';

export class ExplorerPassBridge {
  private passActive = false;
  private passExpiry = 0;
  private capability = 'general';
  private timer: ReturnType<typeof setTimeout> | null = null;

  /**
   * Legacy entry point. A pass is active only after the backend confirms it.
   * Network/API failure must never create a local entitlement or reward.
   */
  async activatePass(_userId?: string): Promise<boolean> {
    const activated = await this.activateViaAd('general');
    if (activated) {
      EventBus.emit('EXPLORER_PASS_ACTIVATED', { expiry: this.passExpiry });
    }
    return activated;
  }
  async activateViaAd(capability: string): Promise<boolean> {
    const res = await economyEngine.claimCapabilityAd(capability);
    return res.success && res.expiresAt
      ? this.acceptServerGrant(res.expiresAt, capability)
      : false;
  }

  /** Accept only a future expiry issued by the authenticated backend. */
  acceptServerGrant(expiresAt: string, capability: string): boolean {
    const expiry = Date.parse(expiresAt);
    if (!Number.isFinite(expiry) || expiry <= Date.now()) return false;
    this.setExpiry(expiry, capability);
    return true;
  }
  private setExpiry(exp: number, capability: string): void {
    this.passActive = true; this.passExpiry = exp; this.capability = capability;
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => this.deactivatePass(), Math.max(0, exp - Date.now()));
  }
  deactivatePass(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.passActive = false;
    this.passExpiry = 0;
    EventBus.emit('EXPLORER_PASS_EXPIRED', { capability: this.capability });
  }
  isPassActive(capability?: string): boolean {
    if (this.passActive && Date.now() > this.passExpiry) { this.deactivatePass(); return false; }
    if (!this.passActive) return false;
    return capability ? (capability === this.capability || this.capability === 'general') : true;
  }
  getRemainingMinutes(): number {
    return this.isPassActive() ? Math.max(0, Math.ceil((this.passExpiry - Date.now()) / 60000)) : 0;
  }
}
export const explorerPassBridge = new ExplorerPassBridge();
