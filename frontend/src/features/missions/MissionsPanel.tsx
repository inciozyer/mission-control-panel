import { type CSSProperties, useState } from 'react'
import { ApiError } from '../../api/http'
import { useTrackStore } from '../tracks/trackStore'
import { missionsApi } from './api'
import { draftProblems, useMissionStore } from './missionStore'
import {
  ACTION_LABELS,
  type Mission,
  type MissionAction,
  STATUS_COLORS,
  STATUS_LABELS,
} from './types'

const errorText = (error: unknown) =>
  error instanceof ApiError || error instanceof Error ? error.message : 'Something went wrong'

export function MissionsPanel() {
  const draft = useMissionStore((state) => state.draft)
  return draft ? <MissionPlanner /> : <MissionList />
}

function MissionList() {
  const missions = useMissionStore((state) => state.missions)
  const selectedId = useMissionStore((state) => state.selectedId)
  const select = useMissionStore((state) => state.select)
  const startDraft = useMissionStore((state) => state.startDraft)
  const sorted = Object.values(missions).sort((a, b) => b.updated_at.localeCompare(a.updated_at))

  return (
    <div className="missions">
      <button type="button" className="btn btn--primary btn--block" onClick={() => startDraft()}>
        + New mission
      </button>
      {sorted.length === 0 && <p className="muted">No missions yet. Plan the first one.</p>}
      <ul className="mission-list">
        {sorted.map((mission) => (
          <li key={mission.id}>
            {mission.id === selectedId ? (
              <MissionDetails mission={mission} onClose={() => select(null)} />
            ) : (
              <button
                type="button"
                className="mission-row"
                onClick={() => select(mission.id)}
              >
                <span className="mission-row__name">{mission.name}</span>
                <StatusBadge mission={mission} />
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function StatusBadge({ mission }: { mission: Pick<Mission, 'status'> }) {
  return (
    <span
      className="status"
      style={{ '--status-color': STATUS_COLORS[mission.status] } as CSSProperties}
    >
      {STATUS_LABELS[mission.status]}
    </span>
  )
}

export function MissionDetails({ mission, onClose }: { mission: Mission; onClose: () => void }) {
  const upsert = useMissionStore((state) => state.upsert)
  const remove = useMissionStore((state) => state.remove)
  const startDraft = useMissionStore((state) => state.startDraft)
  const asset = useTrackStore((state) =>
    mission.asset_track_id ? state.tracks[mission.asset_track_id] : undefined,
  )
  const [error, setError] = useState<string | null>(null)
  const [rejecting, setRejecting] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const run = async (action: MissionAction, actionNote?: string) => {
    setBusy(true)
    setError(null)
    try {
      upsert(await missionsApi.act(mission.id, action, actionNote))
      setRejecting(false)
      setNote('')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const destroy = async () => {
    setBusy(true)
    try {
      await missionsApi.remove(mission.id)
      remove(mission.id)
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <section className="details mission-details" aria-label={`Mission ${mission.name}`}>
      <header className="details__header">
        <h2>{mission.name}</h2>
        <button type="button" className="details__close" onClick={onClose}>
          Close
        </button>
      </header>
      <StatusBadge mission={mission} />
      {mission.description && <p className="mission-details__text">{mission.description}</p>}
      <dl>
        <div className="details__row">
          <dt>Asset</dt>
          <dd>{asset?.callsign ?? mission.asset_track_id ?? 'Unassigned'}</dd>
        </div>
        <div className="details__row">
          <dt>Route</dt>
          <dd>
            {mission.route.length} waypoints · {(mission.route_length_m / 1000).toFixed(1)} km
          </dd>
        </div>
        <div className="details__row">
          <dt>Zone</dt>
          <dd>{mission.zone ? `${mission.zone.length} corners` : 'None'}</dd>
        </div>
        <div className="details__row">
          <dt>Planned by</dt>
          <dd>{mission.created_by}</dd>
        </div>
        {mission.reviewed_by && (
          <div className="details__row">
            <dt>Reviewed by</dt>
            <dd>{mission.reviewed_by}</dd>
          </div>
        )}
      </dl>
      {mission.review_note && <p className="mission-details__note">“{mission.review_note}”</p>}

      {rejecting ? (
        <div className="reject-form">
          <label className="field">
            <span>Reason for rejection</span>
            <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} />
          </label>
          <div className="button-row">
            <button
              type="button"
              className="btn btn--danger"
              disabled={busy || !note.trim()}
              onClick={() => run('reject', note)}
            >
              Reject mission
            </button>
            <button type="button" className="btn btn--ghost" onClick={() => setRejecting(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="button-row">
          {mission.allowed_actions.map((action) => (
            <button
              key={action}
              type="button"
              className={`btn ${action === 'reject' || action === 'abort' ? 'btn--danger' : 'btn--primary'}`}
              disabled={busy}
              onClick={() => (action === 'reject' ? setRejecting(true) : run(action))}
            >
              {ACTION_LABELS[action]}
            </button>
          ))}
          {mission.can_edit && (
            <button type="button" className="btn btn--ghost" onClick={() => startDraft(mission)}>
              Edit
            </button>
          )}
          {mission.can_delete && (
            <button type="button" className="btn btn--ghost" disabled={busy} onClick={destroy}>
              Delete
            </button>
          )}
        </div>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

function MissionPlanner() {
  const draft = useMissionStore((state) => state.draft)!
  const drawMode = useMissionStore((state) => state.drawMode)
  const { updateDraft, setDrawMode, undoPoint, cancelDraft, upsert, select } =
    useMissionStore.getState()
  const tracks = useTrackStore((state) => state.tracks)
  const assets = Object.values(tracks)
    .filter((t) => t.kind !== 'target')
    .sort((a, b) => a.callsign.localeCompare(b.callsign))
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const problems = draftProblems(draft)

  const save = async () => {
    setBusy(true)
    setError(null)
    const input = {
      name: draft.name.trim(),
      description: draft.description.trim(),
      asset_track_id: draft.asset_track_id,
      route: draft.route,
      zone: draft.zone,
    }
    try {
      const saved = draft.id
        ? await missionsApi.update(draft.id, input)
        : await missionsApi.create(input)
      upsert(saved)
      cancelDraft()
      select(saved.id)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      className="planner"
      aria-label="Mission planner"
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
    >
      <h2>{draft.id ? 'Edit mission' : 'New mission'}</h2>
      <label className="field">
        <span>Name</span>
        <input value={draft.name} onChange={(e) => updateDraft({ name: e.target.value })} />
      </label>
      <label className="field">
        <span>Description</span>
        <textarea
          rows={2}
          value={draft.description}
          onChange={(e) => updateDraft({ description: e.target.value })}
        />
      </label>
      <label className="field">
        <span>Assigned asset</span>
        <select
          value={draft.asset_track_id ?? ''}
          onChange={(e) => updateDraft({ asset_track_id: e.target.value || null })}
        >
          <option value="">Unassigned</option>
          {assets.map((track) => (
            <option key={track.id} value={track.id}>
              {track.callsign} ({track.kind})
            </option>
          ))}
        </select>
      </label>

      <div className="draw-tools" role="group" aria-label="Drawing tools">
        <span className="muted">Click on the map to draw:</span>
        <div className="segmented">
          <button
            type="button"
            aria-pressed={drawMode === 'route'}
            onClick={() => setDrawMode('route')}
          >
            Route ({draft.route.length})
          </button>
          <button
            type="button"
            aria-pressed={drawMode === 'zone'}
            onClick={() => setDrawMode('zone')}
          >
            Zone ({draft.zone?.length ?? 0})
          </button>
        </div>
        <div className="button-row">
          <button type="button" className="btn btn--ghost btn--small" onClick={undoPoint}>
            Undo point
          </button>
          {draft.zone && (
            <button
              type="button"
              className="btn btn--ghost btn--small"
              onClick={() => updateDraft({ zone: null })}
            >
              Remove zone
            </button>
          )}
        </div>
        <p className="muted">
          The zone is optional. When set, every waypoint must lie inside it.
        </p>
      </div>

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
          {draft.id ? 'Save changes' : 'Save as draft'}
        </button>
        <button type="button" className="btn btn--ghost" onClick={cancelDraft}>
          Cancel
        </button>
      </div>
    </form>
  )
}
