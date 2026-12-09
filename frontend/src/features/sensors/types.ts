import type { LatLon } from '../tracks/types'

// Mirrors backend/app/schemas/ingest.py.

export interface SensorInfo {
  id: string
  name: string
  lat: number
  lon: number
  alt_m: number
  heading_deg: number
  footprint: LatLon[] | null
}

export interface SensorMessage {
  type: 'sensor'
  sensor: SensorInfo
}

export const SENSOR_COLOR = '#22d3ee'
