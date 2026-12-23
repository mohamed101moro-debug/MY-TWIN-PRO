import * as Location from 'expo-location';
import { apiPost } from '../../lib/httpClient';
import { sharedPresence } from '../vision/VisionBridge';
import { twinEyeIntegrationService } from '../../src/services/TwinEyeIntegrationService';
/** وعي المكان: موقع ← Reverse Geocode ← حفظ last_perception */
export async function refreshPlace(userId: string): Promise<string> {
  try {
    const consents = await twinEyeIntegrationService.getActiveConsents();
    if (!consents.includes('location')) {
      sharedPresence.place = '';
      return '';
    }
    const perm = await Location.requestForegroundPermissionsAsync();
    if (!perm.granted) return sharedPresence.place;
    const pos = await Location.getCurrentPositionAsync({});
    const latestScopes = await twinEyeIntegrationService.getActiveConsents();
    if (!latestScopes.includes('location')) {
      sharedPresence.place = '';
      return '';
    }
    const r: any = await apiPost('/api/vision/place-aware', {
      latitude: pos.coords.latitude,
      longitude: pos.coords.longitude,
    });
    if (r?.place) sharedPresence.place = r.place;
  } catch {}
  return sharedPresence.place;
}
