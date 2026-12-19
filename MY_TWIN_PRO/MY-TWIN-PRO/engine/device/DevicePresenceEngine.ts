import { EventBus } from '../../src/core/EventBus';

export interface DeviceVector { x: number; y: number; z: number; }

export interface DeviceSensors {
  accelerometer: DeviceVector | null;
  gyroscope: DeviceVector | null;
  magnetometer: DeviceVector | null;
  barometer: number | null;
  proximity: number | null;
  lightLevel: number | null;
  audioLevel: number;
  weatherCondition: 'clear' | 'rain' | 'storm' | 'unknown';
  isCharging: boolean;
  stepCount: number;
  deviceBattery: number | null;
  isBatteryLow: boolean;
  isCameraReady: boolean;
  isMicrophoneReady: boolean;
  hasUserPermission: boolean;
  faceDetected: boolean;
  faceBounds: { x: number; y: number; width: number; height: number } | null;
  userWalking: boolean;
  userRunning: boolean;
  userStationary: boolean;
  isNightTime: boolean;
  isQuietTime: boolean;
}

const finite = (value: number): boolean => Number.isFinite(value);
const validVector = (x: number, y: number, z: number): DeviceVector | null =>
  finite(x) && finite(y) && finite(z) ? { x, y, z } : null;

export class DevicePresenceEngine {
  private sensors: DeviceSensors = {
    accelerometer: null, gyroscope: null, magnetometer: null,
    barometer: null, proximity: null, lightLevel: null, audioLevel: 0,
    weatherCondition: 'unknown', isCharging: false, stepCount: 0,
    deviceBattery: null, isBatteryLow: false,
    isCameraReady: false, isMicrophoneReady: false, hasUserPermission: false,
    faceDetected: false, faceBounds: null,
    userWalking: false, userRunning: false, userStationary: true,
    isNightTime: false, isQuietTime: false,
  };

  private _isActive = false;
  get isActive(): boolean { return this._isActive; }
  start(): void { this._isActive = true; }
  stop(): void { this._isActive = false; }

  setUserPermission(granted: boolean): void {
    this.sensors.hasUserPermission = granted === true;
  }

  updateCharging(isCharging: boolean): void {
    this.sensors.isCharging = isCharging === true;
  }

  updateBattery(level: number): void {
    if (!finite(level) || level < 0 || level > 100) return;
    const wasLow = this.sensors.isBatteryLow;
    this.sensors.deviceBattery = level;
    this.sensors.isBatteryLow = level < 20;
    if (!wasLow && this.sensors.isBatteryLow) EventBus.emit('DEVICE_BATTERY_LOW', { level });
  }

  updateAccelerometer(x: number, y: number, z: number): void {
    const value = validVector(x, y, z);
    if (value) this.sensors.accelerometer = value;
  }

  updateGyroscope(x: number, y: number, z: number): void {
    const value = validVector(x, y, z);
    if (value) this.sensors.gyroscope = value;
  }

  updateMagnetometer(x: number, y: number, z: number): void {
    const value = validVector(x, y, z);
    if (value) this.sensors.magnetometer = value;
  }

  updateBarometer(pressure: number): void {
    if (!finite(pressure) || pressure <= 0) return;
    this.sensors.barometer = pressure;
    // Pressure without altitude/calibration is not enough to infer local weather.
  }

  updateLightLevel(illuminance: number): void {
    if (!finite(illuminance) || illuminance < 0) return;
    this.sensors.lightLevel = illuminance;
    // Darkness is not proof of night or quiet hours.
  }

  updateAudioLevel(level: number): void {
    if (!finite(level)) return;
    this.sensors.audioLevel = Math.max(0, Math.min(1, level));
  }

  updateStepCount(steps: number): void {
    if (!finite(steps) || steps < 0) return;
    this.sensors.stepCount = Math.floor(steps);
  }

  updateMovementState(walking: boolean, running: boolean): void {
    this.sensors.userWalking = walking === true;
    this.sensors.userRunning = running === true;
    this.sensors.userStationary = !this.sensors.userWalking && !this.sensors.userRunning;
  }

  updateFaceDetected(bounds: { x: number; y: number; width: number; height: number } | null): void {
    if (bounds && ![bounds.x, bounds.y, bounds.width, bounds.height].every(finite)) return;
    this.sensors.faceDetected = bounds !== null;
    this.sensors.faceBounds = bounds ? { ...bounds } : null;
  }

  updateNightTime(isNight: boolean): void {
    this.sensors.isNightTime = isNight === true;
    this.sensors.isQuietTime = isNight === true;
  }

  clearActivityReadings(): void {
    this.sensors.accelerometer = null;
    this.sensors.gyroscope = null;
    this.sensors.stepCount = 0;
    this.sensors.userWalking = false;
    this.sensors.userRunning = false;
    this.sensors.userStationary = true;
  }

  getSensors(): DeviceSensors {
    return {
      ...this.sensors,
      accelerometer: this.sensors.accelerometer ? { ...this.sensors.accelerometer } : null,
      gyroscope: this.sensors.gyroscope ? { ...this.sensors.gyroscope } : null,
      magnetometer: this.sensors.magnetometer ? { ...this.sensors.magnetometer } : null,
      faceBounds: this.sensors.faceBounds ? { ...this.sensors.faceBounds } : null,
    };
  }
}

export const devicePresenceEngine = new DevicePresenceEngine();
