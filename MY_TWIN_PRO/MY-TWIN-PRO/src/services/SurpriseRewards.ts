import { EventBus } from '../core/EventBus';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { economyEngine } from './EconomyEngine';
import { explorerPassBridge } from './ExplorerPassBridge';

interface SurpriseReward {
  id: string;
  type: 'soul_points' | 'explorer_pass';
  amount: number;
  message_ar: string;
  message_en: string;
  rarity: number;
}

const SURPRISES: SurpriseReward[] = [
  { id: 'small_points', type: 'soul_points', amount: 25, rarity: 0.45, message_ar: 'وجدت بعض النقاط التي تستحقها ✨', message_en: 'I found some points you deserve ✨' },
  { id: 'medium_points', type: 'soul_points', amount: 50, rarity: 0.25, message_ar: 'هدية صغيرة مني لك 🎁', message_en: 'A small gift from me to you 🎁' },
  { id: 'big_points', type: 'soul_points', amount: 100, rarity: 0.15, message_ar: 'أنت تستحق هذا 💜', message_en: 'You deserve this 💜' },
  { id: 'explorer_pass', type: 'explorer_pass', amount: 60, rarity: 0.15, message_ar: 'خذ هذا... ٦٠ دقيقة حرية كاملة 🎫', message_en: 'Take this... 60 minutes of complete freedom 🎫' },
];

export class SurpriseRewards {
  private lastSurpriseDate: string = '';
  private readonly DAYS_BETWEEN_SURPRISES = 7;

  constructor() {
    this.listenToEvents();
  }

  /** الاستماع لأحداث منح المفاجآت */
  private listenToEvents(): void {
    // مستمع SURPRISE_EXPLORER_PASS
    EventBus.on('SURPRISE_EXPLORER_PASS', async (payload: any) => {
      const userId = payload?.userId;
      if (userId) {
        await explorerPassBridge.activatePass(userId);
        console.log('[Surprise] Explorer Pass activated');
      }
    });


  }

  /** التحقق من استحقاق هدية مفاجئة */
  async checkForSurprise(userId: string): Promise<{ eligible: boolean; reward?: SurpriseReward }> {
    if (!userId) return { eligible: false };
    const key = 'mytwin_last_surprise_' + userId;
    const last = await AsyncStorage.getItem(key).catch(() => null);
    if (last) {
      const elapsedDays = (Date.now() - new Date(last).getTime()) / 86400000;
      if (Number.isFinite(elapsedDays) && elapsedDays < this.DAYS_BETWEEN_SURPRISES) {
        return { eligible: false };
      }
    }

    const roll = Math.random();
    let cumulativeProbability = 0;
    for (const surprise of SURPRISES) {
      cumulativeProbability += surprise.rarity;
      if (roll <= cumulativeProbability) {
        await AsyncStorage.setItem(key, new Date().toISOString()).catch(() => {});
        return { eligible: true, reward: surprise };
      }
    }
    return { eligible: false };
  }

  /** منح الهدية */
  async grantSurprise(reward: SurpriseReward, userId: string): Promise<void> {
    switch (reward.type) {
      case 'soul_points':
        await economyEngine.surpriseReward(reward.amount, reward.message_ar);
        break;
      case 'explorer_pass':
        await explorerPassBridge.activatePass(userId);
        break;
    }

    EventBus.emit('SURPRISE_GRANTED', {
      type: reward.type,
      amount: reward.amount,
      message_ar: reward.message_ar,
      message_en: reward.message_en,
    });
  }
}

export const surpriseRewards = new SurpriseRewards();
