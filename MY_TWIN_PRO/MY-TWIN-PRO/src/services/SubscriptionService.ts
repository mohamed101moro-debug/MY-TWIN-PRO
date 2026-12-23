import { commercePlugin, PlanTier, PurchaseResult } from './CommercePlugin';
import { EventBus } from '../core/EventBus';

const TIER_CAPABILITIES: Record<PlanTier, string[]> = {
  free: [
    'chat', 'weather', 'search', 'translate', 'summarize',
    'study', 'content', 'business', 'code', 'smart_home', 'task_manager',
  ],
  plus: [
    'chat', 'weather', 'search', 'translate', 'summarize',
    'study', 'content', 'business', 'code', 'smart_home', 'task_manager',
    'dreams', 'coach',
  ],
  premium: [
    'chat', 'weather', 'search', 'translate', 'summarize',
    'study', 'content', 'business', 'code', 'smart_home', 'task_manager',
    'dreams', 'coach', 'vision', 'prediction', 'proactive',
    'deep_search', 'shadow_mode',
  ],
  pro: [
    'chat', 'weather', 'search', 'translate', 'summarize',
    'study', 'content', 'business', 'code', 'smart_home', 'task_manager',
    'dreams', 'coach', 'vision', 'prediction', 'proactive',
    'deep_search', 'shadow_mode', 'priority_inference',
  ],
  yearly: [
    'chat', 'weather', 'search', 'translate', 'summarize',
    'study', 'content', 'business', 'code', 'smart_home', 'task_manager',
    'dreams', 'coach', 'vision', 'prediction', 'proactive',
    'deep_search', 'shadow_mode',
  ],
};

export class SubscriptionService {
  private currentTier: PlanTier = 'free';
  private capabilities: string[] = TIER_CAPABILITIES.free;
  private isInitialized = false;
  private initializedUserId: string | null = null;

  getCurrentTier(): PlanTier {
    return this.currentTier;
  }

  hasCapability(capability: string): boolean {
    return this.capabilities.includes(capability);
  }

  async initialize(userId: string): Promise<void> {
    if (this.isInitialized && this.initializedUserId === userId) return;
    this.isInitialized = false;
    this.currentTier = 'free';
    this.capabilities = TIER_CAPABILITIES.free;
    await commercePlugin.initialize();
    const subscription = await commercePlugin.getCurrentSubscription(userId);
    if (subscription?.isActive) {
      this.currentTier = subscription.tier;
    } else {
      this.currentTier = 'free';
    }
    this.capabilities = TIER_CAPABILITIES[this.currentTier] || TIER_CAPABILITIES.free;
    this.initializedUserId = userId;
    this.isInitialized = true;
    EventBus.emit('SUBSCRIPTION_INITIALIZED', { tier: this.currentTier, capabilities: this.capabilities });
  }

  async purchase(planId: PlanTier, userId: string): Promise<PurchaseResult> {
    const result = await commercePlugin.purchase(planId, userId);
    if (result.success) {
      this.initializedUserId = userId;
      this.isInitialized = true;
      this.currentTier = result.tier || planId;
      this.capabilities = TIER_CAPABILITIES[this.currentTier] || TIER_CAPABILITIES.free;
      EventBus.emit('SUBSCRIPTION_UPDATED', { tier: this.currentTier, capabilities: this.capabilities });
    }
    return result;
  }

  async restore(userId: string): Promise<PurchaseResult> {
    const result = await commercePlugin.restorePurchases(userId);
    if (result.success && result.tier) {
      this.initializedUserId = userId;
      this.isInitialized = true;
      this.currentTier = result.tier;
      this.capabilities = TIER_CAPABILITIES[result.tier] || TIER_CAPABILITIES.free;
      EventBus.emit('SUBSCRIPTION_RESTORED', { tier: this.currentTier, capabilities: this.capabilities });
    }
    return result;
  }


  async cancel(userId: string): Promise<boolean> {
    const opened = await commercePlugin.cancel(userId);
    if (opened) EventBus.emit('SUBSCRIPTION_MANAGEMENT_OPENED', { userId });
    // Opening the store's management page is not proof of cancellation.
    // Keep the current tier until the verified subscription expiry is returned.
    return opened;
  }
}

export const subscriptionService = new SubscriptionService();
