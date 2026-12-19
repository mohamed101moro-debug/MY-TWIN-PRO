import { devicePresenceEngine } from '../../engine/device/DevicePresenceEngine';
import { sensorCollector } from './SensorCollector';
import type { SensorReadings, SensorStartOptions } from './SensorCollector';

/**
 * Compatibility bridge between the shared sensor collector and MyTwin's
 * existing DevicePresenceEngine. PresenceClient remains the lifecycle caller.
 *
 * Microphone capture is intentionally NOT started here. This bridge starts
 * during normal app bootstrap; recording audio at that point would be an
 * implicit microphone opt-in. A dedicated consent-controlled audio feature
 * must own that permission and recording lifecycle separately.
 */
export class SensorBridge {
  private active = false;
  private generation = 0;
  private startPromise: Promise<void> | null = null;
  private unsubscribe: (() => void) | null = null;

  async start(options: SensorStartOptions = {}): Promise<void> {
    if (options.activityConsent === false) {
      // Revocation clears the in-memory projection as well as stopping native subscriptions.
      devicePresenceEngine.clearActivityReadings();
    }
    if (this.startPromise) {
      await this.startPromise;
      if (!this.active) return this.start(options);
      await sensorCollector.start(options);
      return;
    }
    if (this.active) {
      await sensorCollector.start(options);
      return;
    }

    const generation = ++this.generation;
    this.active = true;
    this.unsubscribe = sensorCollector.subscribe((readings) => {
      if (this.active && this.generation === generation) this.applyReadings(readings);
    });

    const pending = sensorCollector.start(options).catch((error) => {
      if (this.generation === generation) {
        this.active = false;
        this.unsubscribe?.();
        this.unsubscribe = null;
      }
      throw error;
    }).finally(() => {
      if (this.startPromise === pending) this.startPromise = null;
    });

    this.startPromise = pending;
    return pending;
  }

  private applyReadings(readings: Readonly<SensorReadings>): void {
    const accelerometer = readings.accelerometer;
    const gyroscope = readings.gyroscope;
    const magnetometer = readings.magnetometer;

    if (accelerometer) {
      devicePresenceEngine.updateAccelerometer(accelerometer.x, accelerometer.y, accelerometer.z);
    }
    if (gyroscope) {
      devicePresenceEngine.updateGyroscope(gyroscope.x, gyroscope.y, gyroscope.z);
    }
    if (magnetometer) {
      devicePresenceEngine.updateMagnetometer(magnetometer.x, magnetometer.y, magnetometer.z);
    }
    if (readings.pressure !== null) devicePresenceEngine.updateBarometer(readings.pressure);
    if (readings.lightLevel !== null) devicePresenceEngine.updateLightLevel(readings.lightLevel);
    if (readings.steps !== null) devicePresenceEngine.updateStepCount(readings.steps);
    if (readings.batteryLevel !== null) devicePresenceEngine.updateBattery(readings.batteryLevel * 100);
    if (readings.isCharging !== null) devicePresenceEngine.updateCharging(readings.isCharging);
  }

  stop(): void {
    if (!this.active && !this.unsubscribe) return;
    this.active = false;
    this.generation += 1;
    this.unsubscribe?.();
    this.unsubscribe = null;
    sensorCollector.stop();
  }
}

export const sensorBridge = new SensorBridge();
