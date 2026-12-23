/** CapabilityGate — one explicit entitlement map shared with SubscriptionService. */
import { subscriptionService } from './SubscriptionService';
import { explorerPassBridge } from './ExplorerPassBridge';

const CLIENT_TO_CAPABILITY: Record<string, string> = {
  chat: 'chat',
  weather: 'weather',
  search: 'search',
  translate: 'translate',
  summarize: 'summarize',
  study: 'study',
  pass: 'task_manager',
  task_manager: 'task_manager',
  dream: 'dreams',
  dreams: 'dreams',
  content: 'content',
  creator: 'content',
  business: 'business',
  code: 'code',
  code_lab: 'code',
  coach: 'coach',
  life_coach: 'coach',
  smart_home: 'smart_home',
  proactive: 'proactive',
  deep_search: 'deep_search',
  shadow_mode: 'shadow_mode',
  vision: 'vision',
  image_lab: 'vision',
  prediction: 'prediction',
  priority_inference: 'priority_inference',
};

export class CapabilityGate {
  isCapabilityAvailable(capabilityId: string): boolean {
    if (explorerPassBridge.isPassActive(capabilityId)) return true;
    const canonical = CLIENT_TO_CAPABILITY[capabilityId] ?? capabilityId;
    return subscriptionService.hasCapability(canonical);
  }

  getAvailableCapabilities(): string[] {
    return Object.keys(CLIENT_TO_CAPABILITY).filter((capability) =>
      this.isCapabilityAvailable(capability),
    );
  }

  getUpgradeMessage(capabilityId: string): string | null {
    return this.isCapabilityAvailable(capabilityId)
      ? null
      : 'هذه القدرة غير متاحة ضمن باقتك الحالية.';
  }
}

export const capabilityGate = new CapabilityGate();
