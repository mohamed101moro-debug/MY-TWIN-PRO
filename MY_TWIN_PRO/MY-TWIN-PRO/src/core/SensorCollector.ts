import * as Battery from 'expo-battery';
import {
  Accelerometer,
  Barometer,
  Gyroscope,
  LightSensor,
  Magnetometer,
  Pedometer,
} from 'expo-sensors';

export interface SensorVector {
  x: number;
  y: number;
  z: number;
}

export interface SensorReadings {
  accelerometer: SensorVector | null;
  gyroscope: SensorVector | null;
  magnetometer: SensorVector | null;
  lightLevel: number | null;
  pressure: number | null;
  steps: number | null;
  batteryLevel: number | null;
  isCharging: boolean | null;
  lastMotionTs: number;
}

type SensorSubscription = { remove: () => void };
type SensorListener = (readings: Readonly<SensorReadings>) => void;
export interface SensorStartOptions { activityConsent?: boolean; }

const isFiniteNumber = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value);

const toVector = (value: unknown): SensorVector | null => {
  if (!value || typeof value !== 'object') return null;
  const candidate = value as Record<string, unknown>;
  if (
    !isFiniteNumber(candidate.x) ||
    !isFiniteNumber(candidate.y) ||
    !isFiniteNumber(candidate.z)
  ) return null;
  return { x: candidate.x, y: candidate.y, z: candidate.z };
};

class SensorCollector {
  private subscriptions: SensorSubscription[] = [];
  private listeners = new Set<SensorListener>();
  private running = false;
  private generation = 0;
  private startPromise: Promise<void> | null = null;
  private activityConsent = false;
  private readings: SensorReadings = {
    accelerometer: null,
    gyroscope: null,
    magnetometer: null,
    lightLevel: null,
    pressure: null,
    steps: null,
    batteryLevel: null,
    isCharging: null,
    lastMotionTs: 0,
  };

  get isRunning(): boolean { return this.running; }

  getReadings(): SensorReadings {
    return {
      ...this.readings,
      accelerometer: this.readings.accelerometer ? { ...this.readings.accelerometer } : null,
      gyroscope: this.readings.gyroscope ? { ...this.readings.gyroscope } : null,
      magnetometer: this.readings.magnetometer ? { ...this.readings.magnetometer } : null,
    };
  }

  subscribe(listener: SensorListener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private isCurrent(generation: number): boolean {
    return this.running && this.generation === generation;
  }

  private notify(generation: number): void {
    if (!this.isCurrent(generation)) return;
    const snapshot = this.getReadings();
    for (const listener of this.listeners) {
      try { listener(snapshot); } catch { /* Isolate individual consumers. */ }
    }
  }

  private async attach(
    generation: number,
    isAvailable: () => Promise<boolean>,
    createSubscription: () => SensorSubscription | null | Promise<SensorSubscription | null>,
  ): Promise<void> {
    try {
      if (!this.isCurrent(generation) || !(await isAvailable()) || !this.isCurrent(generation)) return;
      const subscription = await createSubscription();
      if (!subscription) return;
      if (!this.isCurrent(generation)) {
        subscription.remove();
        return;
      }
      this.subscriptions.push(subscription);
    } catch {
      // A missing sensor or unsupported platform capability is non-fatal.
    }
  }

  async start(options: SensorStartOptions = {}): Promise<void> {
    if (typeof options.activityConsent === "boolean" && options.activityConsent !== this.activityConsent) {
      this.activityConsent = options.activityConsent;
      if (!this.activityConsent) {
        this.readings.accelerometer = null;
        this.readings.gyroscope = null;
        this.readings.steps = null;
        this.readings.lastMotionTs = 0;
      }
      if (this.running) this.stop();
    }
    if (this.startPromise) {
      await this.startPromise;
      if (!this.running) return this.start();
      return;
    }
    if (this.running) return;

    this.running = true;
    const generation = ++this.generation;
    const pending = this.startSensors(generation, this.activityConsent)
      .catch((error) => {
        if (this.generation === generation) this.stop();
        throw error;
      })
      .finally(() => {
        if (this.startPromise === pending) this.startPromise = null;
      });
    this.startPromise = pending;
    return pending;
  }

  private async startSensors(generation: number, activityConsent: boolean): Promise<void> {
    // Motion and step data are all covered by the explicit activity consent.
    if (activityConsent) {
      await this.attach(generation, () => Accelerometer.isAvailableAsync(), () => {
        Accelerometer.setUpdateInterval(100);
        return Accelerometer.addListener((sample) => {
          const value = toVector(sample);
          if (!value || !this.isCurrent(generation)) return;
          this.readings.accelerometer = value;
          this.readings.lastMotionTs = Date.now();
          this.notify(generation);
        });
      });
  
      await this.attach(generation, () => Gyroscope.isAvailableAsync(), () => {
        Gyroscope.setUpdateInterval(150);
        return Gyroscope.addListener((sample) => {
          const value = toVector(sample);
          if (!value || !this.isCurrent(generation)) return;
          this.readings.gyroscope = value;
          this.notify(generation);
        });
      });
  
      }

    await this.attach(generation, () => Magnetometer.isAvailableAsync(), () => {
      Magnetometer.setUpdateInterval(200);
      return Magnetometer.addListener((sample) => {
        const value = toVector(sample);
        if (!value || !this.isCurrent(generation)) return;
        this.readings.magnetometer = value;
        this.notify(generation);
      });
    });

    await this.attach(generation, () => LightSensor.isAvailableAsync(), () => {
      LightSensor.setUpdateInterval(1000);
      return LightSensor.addListener((sample) => {
        const value = (sample as { illuminance?: unknown } | null)?.illuminance;
        if (!isFiniteNumber(value) || value < 0 || !this.isCurrent(generation)) return;
        this.readings.lightLevel = value;
        this.notify(generation);
      });
    });

    await this.attach(generation, () => Barometer.isAvailableAsync(), () => {
      Barometer.setUpdateInterval(1000);
      return Barometer.addListener((sample) => {
        const value = (sample as { pressure?: unknown } | null)?.pressure;
        if (!isFiniteNumber(value) || value <= 0 || !this.isCurrent(generation)) return;
        this.readings.pressure = value;
        this.notify(generation);
      });
    });

    await this.attach(generation, async () => true, async () => {
      const [level, state] = await Promise.all([
        Battery.getBatteryLevelAsync(),
        Battery.getBatteryStateAsync(),
      ]);
      if (!this.isCurrent(generation)) return null;
      this.readings.batteryLevel = isFiniteNumber(level) && level >= 0 && level <= 1 ? level : null;
      this.readings.isCharging = state === Battery.BatteryState.CHARGING || state === Battery.BatteryState.FULL;
      this.notify(generation);

      const levelSubscription = Battery.addBatteryLevelListener(({ batteryLevel }) => {
        if (!this.isCurrent(generation)) return;
        this.readings.batteryLevel = isFiniteNumber(batteryLevel) && batteryLevel >= 0 && batteryLevel <= 1
          ? batteryLevel : null;
        this.notify(generation);
      });
      const stateSubscription = Battery.addBatteryStateListener(({ batteryState }) => {
        if (!this.isCurrent(generation)) return;
        this.readings.isCharging = batteryState === Battery.BatteryState.CHARGING || batteryState === Battery.BatteryState.FULL;
        this.notify(generation);
      });
      return {
        remove: () => {
          levelSubscription.remove();
          stateSubscription.remove();
        },
      };
    });

    // Activity history is opt-in; no pedometer reads occur without verified consent.
    if (activityConsent) {
      await this.attach(generation, () => Pedometer.isAvailableAsync(), async () => {
        const now = new Date();
        const dayStart = new Date(now);
        dayStart.setHours(0, 0, 0, 0);
        const baseline = await Pedometer.getStepCountAsync(dayStart, now);
        if (!this.isCurrent(generation) || !baseline || !isFiniteNumber(baseline.steps)) return null;
  
        let lastSessionSteps = 0;
        this.readings.steps = Math.max(0, baseline.steps);
        this.notify(generation);
        return Pedometer.watchStepCount((sample) => {
          if (!this.isCurrent(generation) || !isFiniteNumber(sample?.steps)) return;
          const sessionSteps = Math.max(0, sample.steps);
          if (sessionSteps < lastSessionSteps) return;
          lastSessionSteps = sessionSteps;
          this.readings.steps = Math.max(0, baseline.steps) + sessionSteps;
          this.notify(generation);
        });
      });
    }
  }

  stop(): void {
    this.running = false;
    this.generation += 1;
    const subscriptions = this.subscriptions;
    this.subscriptions = [];
    for (const subscription of subscriptions) {
      try { subscription.remove(); } catch { /* Continue cleanup. */ }
    }
  }
}

export const sensorCollector = new SensorCollector();
export default sensorCollector;
