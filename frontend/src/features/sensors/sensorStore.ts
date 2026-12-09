import { create } from 'zustand'
import { apiFetch } from '../../api/http'
import type { SensorInfo } from './types'

/** A sensor that has not reported for this long is drawn faded. */
export const SENSOR_STALE_MS = 10_000

interface SensorState {
  sensors: Record<string, SensorInfo>
  seenAt: Record<string, number>
  setAll: (sensors: SensorInfo[]) => void
  update: (sensor: SensorInfo) => void
}

export const useSensorStore = create<SensorState>()((set) => ({
  sensors: {},
  seenAt: {},
  setAll: (sensors) => {
    const now = Date.now()
    set({
      sensors: Object.fromEntries(sensors.map((s) => [s.id, s])),
      seenAt: Object.fromEntries(sensors.map((s) => [s.id, now])),
    })
  },
  update: (sensor) =>
    set((state) => ({
      sensors: { ...state.sensors, [sensor.id]: sensor },
      seenAt: { ...state.seenAt, [sensor.id]: Date.now() },
    })),
}))

export const fetchSensors = () => apiFetch<SensorInfo[]>('/api/v1/sensors')
