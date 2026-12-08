import type { LatLon } from '../tracks/types'

// Mirrors backend/app/schemas/geofence.py.

export interface Geofence {
  id: string
  name: string
  polygon: LatLon[]
  active: boolean
  created_by: string
  created_at: string
}

export interface GeofenceInput {
  name: string
  polygon: LatLon[]
  active?: boolean
}

export interface GeofenceChangeMessage {
  type: 'geofence'
  change: 'upsert' | 'delete'
  geofence: Geofence
}

export const GEOFENCE_COLOR = '#ef4444'
