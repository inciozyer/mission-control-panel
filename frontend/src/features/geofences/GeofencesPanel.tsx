import { useState } from 'react'
import { ApiError } from '../../api/http'
import { useAuthStore } from '../auth/authStore'
import { atLeast } from '../auth/types'
import { useMissionStore } from '../missions/missionStore'
import { geofencesApi } from './api'
import { geofenceDraftProblems, useGeofenceStore } from './geofenceStore'
import type { Geofence } from './types'

const errorText = (error: unknown) =>
  error instanceof ApiError || error instanceof Error ? error.message : 'Something went wrong'

/** Restricted areas: everyone sees them, commanders and admins manage them. */
export function GeofencesPanel() {
  const user = useAuthStore((state) => state.user)
  const draft = useGeofenceStore((state) => state.draft)
  const canManage = user ? atLeast(user.role, 'commander') : false

  if (draft && canManage) return <GeofenceForm />
  return <GeofenceList canManage={canManage} />
}

function GeofenceList({ canManage }: { canManage: boolean }) {
  const geofences = useGeofenceStore((state) => state.geofences)
  const sorted = Object.values(geofences).sort((a, b) => a.created_at.localeCompare(b.created_at))

  const start = () => {
    useMissionStore.getState().cancelDraft()
    useGeofenceStore.getState().startDraft()
  }

  return (
    <div className="geofences">
      <p className="muted">
        Any track entering an active restricted area raises an alert (critical for hostile tracks).
      </p>
      {canManage && (
        <button type="button" className="btn btn--primary btn--block" onClick={start}>
          + New restricted area
        </button>
      )}
      {sorted.length === 0 && <p className="muted">No restricted areas.</p>}
      <ul className="geofence-list">
        {sorted.map((fence) => (
          <GeofenceRow key={fence.id} fence={fence} canManage={canManage} />
        ))}
      </ul>
    </div>
  )
}

function GeofenceRow({ fence, canManage }: { fence: Geofence; canManage: boolean }) {
  const { upsert, remove } = useGeofenceStore.getState()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const act = async (work: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await work()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className={`geofence-row${fence.active ? '' : ' geofence-row--inactive'}`}>
      <div className="geofence-row__info">
        <span className="geofence-row__name">{fence.name}</span>
        <span className="muted">
          {fence.polygon.length} corners · by {fence.created_by}
          {fence.active ? '' : ' · inactive'}
        </span>
      </div>
      {canManage && (
        <div className="button-row">
          <button
            type="button"
            className="btn btn--ghost btn--small"
            disabled={busy}
            onClick={() => act(async () => upsert(await geofencesApi.setActive(fence.id, !fence.active)))}
          >
            {fence.active ? 'Disable' : 'Enable'}
          </button>
          <button
            type="button"
            className="btn btn--ghost btn--small"
            disabled={busy}
            aria-label={`Delete ${fence.name}`}
            onClick={() =>
              act(async () => {
                await geofencesApi.remove(fence.id)
                remove(fence.id)
              })
            }
          >
            Delete
          </button>
        </div>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </li>
  )
}

function GeofenceForm() {
  const draft = useGeofenceStore((state) => state.draft)!
  const { setDraftName, undoCorner, cancelDraft, upsert } = useGeofenceStore.getState()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const problems = geofenceDraftProblems(draft)

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      upsert(await geofencesApi.create({ name: draft.name.trim(), polygon: draft.polygon }))
      cancelDraft()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      className="planner"
      aria-label="Restricted area"
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
    >
      <h2>New restricted area</h2>
      <label className="field">
        <span>Name</span>
        <input value={draft.name} onChange={(e) => setDraftName(e.target.value)} />
      </label>
      <p className="muted">Click the corners of the area on the map ({draft.polygon.length}).</p>
      <button type="button" className="btn btn--ghost btn--small" onClick={undoCorner}>
        Undo corner
      </button>
      {problems.length > 0 && (
        <ul className="hint-list">
          {problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="button-row">
        <button type="submit" className="btn btn--primary" disabled={busy || problems.length > 0}>
          Save area
        </button>
        <button type="button" className="btn btn--ghost" onClick={cancelDraft}>
          Cancel
        </button>
      </div>
    </form>
  )
}
