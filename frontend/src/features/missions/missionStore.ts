import { create } from 'zustand'
import type { LatLon } from '../tracks/types'
import type { Mission, MissionInput } from './types'

export type DrawMode = 'route' | 'zone' | null

/** Mission being drawn or edited. ``id`` is set when editing an existing mission. */
export interface Draft extends MissionInput {
  id: string | null
  zone: LatLon[] | null
}

interface MissionState {
  missions: Record<string, Mission>
  selectedId: string | null
  draft: Draft | null
  drawMode: DrawMode
  setAll: (missions: Mission[]) => void
  upsert: (mission: Mission) => void
  remove: (id: string) => void
  select: (id: string | null) => void
  startDraft: (mission?: Mission) => void
  updateDraft: (changes: Partial<MissionInput>) => void
  setDrawMode: (mode: DrawMode) => void
  addPoint: (point: LatLon) => void
  undoPoint: () => void
  cancelDraft: () => void
}

export const emptyDraft = (): Draft => ({
  id: null,
  name: '',
  description: '',
  asset_track_id: null,
  route: [],
  zone: null,
})

/** Pure helper: add a clicked point to the route or the zone, depending on the mode. */
export function addPointToDraft(draft: Draft, mode: DrawMode, point: LatLon): Draft {
  if (mode === 'route') return { ...draft, route: [...draft.route, point] }
  if (mode === 'zone') return { ...draft, zone: [...(draft.zone ?? []), point] }
  return draft
}

export function undoPointInDraft(draft: Draft, mode: DrawMode): Draft {
  if (mode === 'route') return { ...draft, route: draft.route.slice(0, -1) }
  if (mode === 'zone') {
    const zone = (draft.zone ?? []).slice(0, -1)
    return { ...draft, zone: zone.length ? zone : null }
  }
  return draft
}

export const useMissionStore = create<MissionState>()((set) => ({
  missions: {},
  selectedId: null,
  draft: null,
  drawMode: null,
  setAll: (missions) => set({ missions: Object.fromEntries(missions.map((m) => [m.id, m])) }),
  upsert: (mission) => set((state) => ({ missions: { ...state.missions, [mission.id]: mission } })),
  remove: (id) =>
    set((state) => {
      const { [id]: _removed, ...rest } = state.missions
      return { missions: rest, selectedId: state.selectedId === id ? null : state.selectedId }
    }),
  select: (id) => set({ selectedId: id }),
  startDraft: (mission) =>
    set({
      draft: mission
        ? {
            id: mission.id,
            name: mission.name,
            description: mission.description,
            asset_track_id: mission.asset_track_id,
            route: mission.route,
            zone: mission.zone,
          }
        : emptyDraft(),
      drawMode: 'route',
      selectedId: mission?.id ?? null,
    }),
  updateDraft: (changes) =>
    set((state) => (state.draft ? { draft: { ...state.draft, ...changes } } : {})),
  setDrawMode: (drawMode) => set({ drawMode }),
  addPoint: (point) =>
    set((state) => (state.draft ? { draft: addPointToDraft(state.draft, state.drawMode, point) } : {})),
  undoPoint: () =>
    set((state) => (state.draft ? { draft: undoPointInDraft(state.draft, state.drawMode) } : {})),
  cancelDraft: () => set({ draft: null, drawMode: null }),
}))

/** Lightweight checks mirroring the API, so the form can explain problems before saving. */
export function draftProblems(draft: Draft): string[] {
  const problems: string[] = []
  if (draft.name.trim().length < 3) problems.push('Name needs at least 3 characters')
  if (draft.route.length < 2) problems.push('Click at least 2 waypoints on the map')
  if (draft.zone && draft.zone.length < 3) problems.push('A zone needs at least 3 corners')
  return problems
}
