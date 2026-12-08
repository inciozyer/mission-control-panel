import { create } from 'zustand'
import type { LatLon } from '../tracks/types'
import type { Geofence } from './types'

/** A restricted area being drawn: its name and the corners clicked so far. */
export interface GeofenceDraft {
  name: string
  polygon: LatLon[]
}

interface GeofenceState {
  geofences: Record<string, Geofence>
  draft: GeofenceDraft | null
  setAll: (geofences: Geofence[]) => void
  upsert: (geofence: Geofence) => void
  remove: (id: string) => void
  startDraft: () => void
  setDraftName: (name: string) => void
  addCorner: (point: LatLon) => void
  undoCorner: () => void
  cancelDraft: () => void
}

export const useGeofenceStore = create<GeofenceState>()((set) => ({
  geofences: {},
  draft: null,
  setAll: (geofences) =>
    set({ geofences: Object.fromEntries(geofences.map((g) => [g.id, g])) }),
  upsert: (geofence) =>
    set((state) => ({ geofences: { ...state.geofences, [geofence.id]: geofence } })),
  remove: (id) =>
    set((state) => {
      const { [id]: _removed, ...rest } = state.geofences
      return { geofences: rest }
    }),
  startDraft: () => set({ draft: { name: '', polygon: [] } }),
  setDraftName: (name) => set((state) => (state.draft ? { draft: { ...state.draft, name } } : {})),
  addCorner: (point) =>
    set((state) =>
      state.draft ? { draft: { ...state.draft, polygon: [...state.draft.polygon, point] } } : {},
    ),
  undoCorner: () =>
    set((state) =>
      state.draft ? { draft: { ...state.draft, polygon: state.draft.polygon.slice(0, -1) } } : {},
    ),
  cancelDraft: () => set({ draft: null }),
}))

export function geofenceDraftProblems(draft: GeofenceDraft): string[] {
  const problems: string[] = []
  if (draft.name.trim().length < 3) problems.push('Name needs at least 3 characters')
  if (draft.polygon.length < 3) problems.push('Click at least 3 corners on the map')
  return problems
}
