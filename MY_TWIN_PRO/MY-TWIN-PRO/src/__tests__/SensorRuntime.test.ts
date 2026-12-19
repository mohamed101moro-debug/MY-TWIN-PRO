jest.mock('expo-battery', () => {
  const levelListeners: Array<(event: any) => void> = [];
  const stateListeners: Array<(event: any) => void> = [];
  const BatteryState = { UNKNOWN: 0, UNPLUGGED: 1, CHARGING: 2, FULL: 3 };
  const makeSubscription = (listeners: Array<(event: any) => void>, callback: (event: any) => void) => {
    listeners.push(callback);
    let active = true;
    return { remove: jest.fn(() => {
      if (!active) return;
      active = false;
      const index = listeners.indexOf(callback);
      if (index >= 0) listeners.splice(index, 1);
    }) };
  };
  return {
    BatteryState,
    levelListeners,
    stateListeners,
    getBatteryLevelAsync: jest.fn(async () => 0.73),
    getBatteryStateAsync: jest.fn(async () => BatteryState.CHARGING),
    addBatteryLevelListener: jest.fn((callback: (event: any) => void) => makeSubscription(levelListeners, callback)),
    addBatteryStateListener: jest.fn((callback: (event: any) => void) => makeSubscription(stateListeners, callback)),
  };

});

jest.mock('expo-sensors', () => {
  const createSensor = () => {
    const listeners: Array<(sample: any) => void> = [];
    return {
      listeners,
      isAvailableAsync: jest.fn(async () => true),
      setUpdateInterval: jest.fn(),
      addListener: jest.fn((callback: (sample: any) => void) => {
        listeners.push(callback);
        let active = true;
        return {
          remove: jest.fn(() => {
            if (!active) return;
            active = false;
            const index = listeners.indexOf(callback);
            if (index >= 0) listeners.splice(index, 1);
          }),
        };
      }),
      emit: (sample: any) => listeners.slice().forEach((callback) => callback(sample)),
    };
  };

  const Accelerometer = createSensor();
  const Gyroscope = createSensor();
  const Magnetometer = createSensor();
  const LightSensor = createSensor();
  const Barometer = createSensor();
  const Pedometer: any = createSensor();
  Pedometer.getStepCountAsync = jest.fn(async () => ({ steps: 40 }));
  Pedometer.watchStepCount = jest.fn((callback: (sample: any) => void) => {
    Pedometer.listeners.push(callback);
    let active = true;
    return {
      remove: jest.fn(() => {
        if (!active) return;
        active = false;
        const index = Pedometer.listeners.indexOf(callback);
        if (index >= 0) Pedometer.listeners.splice(index, 1);
      }),
    };
  });
  return { Accelerometer, Gyroscope, Magnetometer, LightSensor, Barometer, Pedometer };
});

import { sensorBridge } from '../core/SensorBridge';
import { sensorCollector } from '../core/SensorCollector';
import { DevicePresenceEngine, devicePresenceEngine } from '../../engine/device/DevicePresenceEngine';
import { presenceClient } from '../core/PresenceClient';
import { stateBus } from '../core/StateBus';

const sensors = jest.requireMock('expo-sensors') as any;
const battery = jest.requireMock('expo-battery') as any;
const allSensors = [
  sensors.Accelerometer,
  sensors.Gyroscope,
  sensors.Magnetometer,
  sensors.LightSensor,
  sensors.Barometer,
  sensors.Pedometer,
];

describe('MyTwin shared sensor runtime', () => {
  beforeEach(async () => {
    presenceClient.stop();
    sensorBridge.stop();
    sensorCollector.stop();
    devicePresenceEngine.clearActivityReadings();
    // Reset persisted in-memory consent state between isolated tests.
    await sensorCollector.start({ activityConsent: false });
    sensorCollector.stop();
    allSensors.forEach((sensor) => {
      sensor.listeners.length = 0;
      sensor.isAvailableAsync.mockReset().mockResolvedValue(true);
      sensor.setUpdateInterval.mockClear();
      sensor.addListener.mockClear();
    });
    sensors.Pedometer.getStepCountAsync.mockReset().mockResolvedValue({ steps: 40 });
    sensors.Pedometer.watchStepCount.mockClear();
    battery.levelListeners.length = 0;
    battery.stateListeners.length = 0;
    battery.getBatteryLevelAsync.mockReset().mockResolvedValue(0.73);
    battery.getBatteryStateAsync.mockReset().mockResolvedValue(battery.BatteryState.CHARGING);
    battery.addBatteryLevelListener.mockClear();
    battery.addBatteryStateListener.mockClear();
  });

  afterEach(() => {
    presenceClient.stop();
    sensorBridge.stop();
    sensorCollector.stop();
  });

  it('routes all supported readings into the existing presence engine and removes subscriptions', async () => {
    const listener = jest.fn();
    const unsubscribe = sensorCollector.subscribe(listener);
    await Promise.all([sensorBridge.start({ activityConsent: true }), sensorBridge.start({ activityConsent: true })]);

    expect(sensorCollector.isRunning).toBe(true);
    expect(sensors.Accelerometer.addListener).toHaveBeenCalledTimes(1);
    expect(sensors.Gyroscope.addListener).toHaveBeenCalledTimes(1);
    expect(sensors.Magnetometer.addListener).toHaveBeenCalledTimes(1);
    expect(sensors.LightSensor.addListener).toHaveBeenCalledTimes(1);
    expect(sensors.Barometer.addListener).toHaveBeenCalledTimes(1);
    expect(sensors.Pedometer.watchStepCount).toHaveBeenCalledTimes(1);

    sensors.Accelerometer.emit({ x: 1, y: 2, z: 3 });
    sensors.Gyroscope.emit({ x: 4, y: 5, z: 6 });
    sensors.Magnetometer.emit({ x: 7, y: 8, z: 9 });
    sensors.LightSensor.emit({ illuminance: 120 });
    sensors.Barometer.emit({ pressure: 1013 });
    sensors.Pedometer.emit({ steps: 3 });

    const snapshot = devicePresenceEngine.getSensors();
    expect(snapshot.accelerometer).toEqual({ x: 1, y: 2, z: 3 });
    expect(snapshot.gyroscope).toEqual({ x: 4, y: 5, z: 6 });
    expect(snapshot.magnetometer).toEqual({ x: 7, y: 8, z: 9 });
    expect(snapshot.lightLevel).toBe(120);
    expect(snapshot.barometer).toBe(1013);
    expect(snapshot.stepCount).toBe(43);
    expect(snapshot.deviceBattery).toBe(73);
    expect(snapshot.isCharging).toBe(true);
    expect(listener).toHaveBeenCalled();

    unsubscribe();
    sensorBridge.stop();
    expect(sensorCollector.isRunning).toBe(false);
    allSensors.forEach((sensor) => expect(sensor.listeners).toHaveLength(0));
    expect(battery.levelListeners).toHaveLength(0);
    expect(battery.stateListeners).toHaveLength(0);
  });

  it('does not attach a late hardware listener after stop invalidates startup', async () => {
    let resolveAvailability!: (available: boolean) => void;
    sensors.Accelerometer.isAvailableAsync.mockImplementationOnce(
      () => new Promise<boolean>((resolve) => { resolveAvailability = resolve; }),
    );
    const startup = sensorCollector.start({ activityConsent: true });
    sensorCollector.stop();
    resolveAvailability(true);
    await startup;
    expect(sensors.Accelerometer.addListener).not.toHaveBeenCalled();
    expect(sensorCollector.isRunning).toBe(false);
  });

  it('isolates invalid samples and does not infer weather or night from raw pressure/light', async () => {
    await sensorBridge.start({ activityConsent: true });
    const before = devicePresenceEngine.getSensors();
    sensors.Accelerometer.emit({ x: Number.NaN, y: 1, z: 2 });
    sensors.Magnetometer.emit({ x: 1, y: Number.POSITIVE_INFINITY, z: 2 });
    sensors.LightSensor.emit({ illuminance: -10 });
    sensors.Barometer.emit({ pressure: 0 });
    const snapshot = devicePresenceEngine.getSensors();
    expect(snapshot.accelerometer).toEqual(before.accelerometer);
    expect(snapshot.magnetometer).toEqual(before.magnetometer);
    expect(snapshot.lightLevel).toBe(before.lightLevel);
    expect(snapshot.barometer).toBe(before.barometer);
    expect(snapshot.weatherCondition).toBe('unknown');
    expect(snapshot.isNightTime).toBe(false);
  });

  it('validates battery, audio, and defensive snapshot values', () => {
    const engine = new DevicePresenceEngine();
    engine.updateBattery(17);
    expect(engine.getSensors().isBatteryLow).toBe(true);
    engine.updateBattery(170);
    expect(engine.getSensors().deviceBattery).toBe(17);
    engine.updateAudioLevel(2);
    expect(engine.getSensors().audioLevel).toBe(1);
    engine.updateMagnetometer(1, 2, 3);
    const snapshot = engine.getSensors();
    snapshot.magnetometer!.x = 99;
    expect(engine.getSensors().magnetometer).toEqual({ x: 1, y: 2, z: 3 });
  });

  it('projects battery fraction correctly and owns its timer through the authenticated lifecycle', async () => {
    await presenceClient.start();
    expect(stateBus.getState().batteryLevel).toBeCloseTo(0.73);
    expect(stateBus.getState().isCharging).toBe(true);
    presenceClient.stop();
    expect(sensorCollector.isRunning).toBe(false);
  });

  it('does not create a projection timer when startup is stopped while awaiting a sensor', async () => {
    let resolveAvailability!: (available: boolean) => void;
    sensors.Accelerometer.isAvailableAsync.mockImplementationOnce(
      () => new Promise<boolean>((resolve) => { resolveAvailability = resolve; }),
    );
    const intervalSpy = jest.spyOn(global, 'setInterval');
    const startup = presenceClient.start({ activityConsent: true });
    presenceClient.stop();
    resolveAvailability(true);
    await startup;
    expect(intervalSpy).not.toHaveBeenCalled();
    intervalSpy.mockRestore();
  });

  it('does not collect activity data without explicit consent', async () => {
    await sensorBridge.start();
    expect(sensors.Accelerometer.addListener).not.toHaveBeenCalled();
    expect(sensors.Gyroscope.addListener).not.toHaveBeenCalled();
    expect(sensors.Pedometer.getStepCountAsync).not.toHaveBeenCalled();
    expect(sensors.Pedometer.watchStepCount).not.toHaveBeenCalled();
    expect(devicePresenceEngine.getSensors().stepCount).toBe(0);
  });

  it('stops pedometer collection immediately when activity consent is revoked', async () => {
    await sensorBridge.start({ activityConsent: true });
    expect(sensors.Pedometer.watchStepCount).toHaveBeenCalledTimes(1);
    expect(sensors.Pedometer.listeners.length).toBe(1);

    await sensorBridge.start({ activityConsent: false });

    expect(sensors.Pedometer.listeners).toHaveLength(0);
    expect(sensors.Pedometer.getStepCountAsync).toHaveBeenCalledTimes(1);
    expect(devicePresenceEngine.getSensors().accelerometer).toBeNull();
    expect(devicePresenceEngine.getSensors().gyroscope).toBeNull();
    expect(devicePresenceEngine.getSensors().stepCount).toBe(0);
  });

});
