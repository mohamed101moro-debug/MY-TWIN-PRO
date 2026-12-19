import { apiGet, apiPost } from '../../lib/httpClient';
import { Linking, Platform } from 'react-native';
import {
  initializeIAP,
  purchaseSubscription as iapPurchase,
  restorePurchases as iapRestore,
  disconnectIAP,
  PRODUCT_IDS,
} from '../../lib/iapService';

export type PlanTier = 'free' | 'plus' | 'premium' | 'pro' | 'yearly';

export interface PlanInfo {
  tier: PlanTier;
  name: string;
  price: number;
  messages: number;
  features: string[];
  isActive: boolean;
  expiresAt?: string;
}

export interface PurchaseResult {
  success: boolean;
  tier?: PlanTier;
  message?: string;
  cancelled?: boolean;
  needsRestore?: boolean;
}

export class CommercePlugin {
  private initialized = false;

  async initialize(): Promise<boolean> {
    if (this.initialized) return true;
    try {
      if (typeof initializeIAP === 'function') {
        const ok = await initializeIAP();
        if (ok) {
          this.initialized = true;
          return true;
        }
      }
      await apiGet('/api/billing/health');
      this.initialized = true;
      return true;
    } catch (e) {
      console.warn('[CommercePlugin] فشل التهيئة:', e);
      return false;
    }
  }

  async getProducts(): Promise<PlanInfo[]> {
    try {
      const res = await apiGet('/api/billing/plans');
      const plans = (res?.plans || []).map((p: any) => ({
        tier: (p.tier as PlanTier),
        name: p.name,
        price: p.price,
        messages: p.messages,
        features: p.features,
        isActive: p.isActive,
        expiresAt: p.expiresAt,
      }));
      return plans;
    } catch (e) {
      return [];
    }
  }

  async purchase(planId: PlanTier, userId: string): Promise<PurchaseResult> {
    const productId = PRODUCT_IDS[planId as keyof typeof PRODUCT_IDS];
    if (!productId) {
      return { success: false, message: `معرف منتج غير صالح: ${planId}` };
    }

    try {
      if (typeof iapPurchase === 'function') {
        const result: any = await iapPurchase(planId, userId);
        return {
          success: result.success || false,
          tier: (result.tier as PlanTier) || planId,
          message: result.message || '',
          cancelled: result.cancelled || false,
          needsRestore: result.needsRestore || false,
        } as PurchaseResult;
      }

      return { success: false, message: 'Google Play Billing is unavailable on this device' };
    } catch (e: any) {
      return { success: false, message: e.message || 'فشل الشراء' };
    }
  }

  async restorePurchases(userId: string): Promise<PurchaseResult> {
    try {
      if (typeof iapRestore === 'function') {
        const result: any = await iapRestore(userId);
        return {
          success: result.success || false,
          tier: (result.tier as PlanTier),
          message: result.message || '',
          cancelled: result.cancelled || false,
          needsRestore: result.needsRestore || false,
        } as PurchaseResult;
      }
      return { success: false, message: 'الاستعادة غير متاحة على هذا الجهاز' };
    } catch (e: any) {
      return { success: false, message: e.message };
    }
  }

  async verifyPurchase(purchaseToken: string, _userId: string, productId: string): Promise<boolean> {
    if (!productId || !purchaseToken) return false;
    try {
      const result = await apiPost('/api/billing/verify', {
        product_id: productId,
        purchase_token: purchaseToken,
      });
      return result?.success === true;
    } catch {
      return false;
    }
  }

  async getCurrentSubscription(_userId: string): Promise<any> {
    try {
      const status = await apiGet('/api/billing/status');
      return {
        tier: status?.tier || 'free',
        is_active: status?.is_active === true,
        expires_at: status?.expires_at || null,
      };
    } catch {
      return { tier: 'free', is_active: false };
    }
  }

  async cancel(_userId: string): Promise<boolean> {
    try {
      const url = Platform.OS === 'ios'
        ? 'https://apps.apple.com/account/subscriptions'
        : 'https://play.google.com/store/account/subscriptions?package=com.soulsync.mytwin';
      await Linking.openURL(url);
      return true;
    } catch {
      return false;
    }
  }

  onPurchaseUpdate(callback: (result: PurchaseResult) => void): () => void {
    const { EventBus } = require('../core/EventBus');
    return EventBus.on('SUBSCRIPTION_UPDATED', callback);
  }

  disconnect(): void {
    if (typeof disconnectIAP === 'function') {
      disconnectIAP();
    }
  }
}

export const commercePlugin = new CommercePlugin();
