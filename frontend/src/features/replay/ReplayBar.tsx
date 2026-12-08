import { useEffect } from 'react'
import { useMissionStore } from '../missions/missionStore'
import { formatDuration } from './interpolate'
import { SPEEDS, useReplayStore } from './replayStore'

const PRESETS = [5, 15, 30, 60]
/** Re-render the map about 10 times a second while playing; smooth enough and cheap. */
const FRAME_MS = 100

function clock(ms: number): string {
  return new Date(ms).toLocaleTimeString([], { hour12: false })
}

/** Playback controls shown over the map in replay mode. */
export function ReplayBar() {
  const state = useReplayStore()
  const missions = useMissionStore((s) => s.missions)
  const { data, t, startMs, endMs, playing, speed, loading, error, label } = state

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    const timer = setInterval(() => {
      const now = performance.now()
      useReplayStore.getState().advance(now - last)
      last = now
    }, FRAME_MS)
    return () => clearInterval(timer)
  }, [playing])

  const missionOptions = Object.values(missions)
    .filter((m) => m.status !== 'draft')
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))

  return (
    <section className="replay-bar" aria-label="Replay controls">
      <div className="replay-bar__row">
        <button
          type="button"
          className="btn btn--primary btn--small replay-bar__play"
          disabled={!data || loading}
          onClick={() => state.setPlaying(!playing)}
        >
          {playing ? 'Pause' : 'Play'}
        </button>
        <div className="segmented replay-bar__speed" role="group" aria-label="Speed">
          {SPEEDS.map((s) => (
            <button key={s} type="button" aria-pressed={speed === s} onClick={() => state.setSpeed(s)}>
              {s}×
            </button>
          ))}
        </div>
        <span className="replay-bar__time" aria-label="Replay time">
          {data ? clock(t) : '--:--:--'}
        </span>
        <span className="muted">
          {data ? `${formatDuration(t - startMs)} / ${formatDuration(endMs - startMs)}` : ''}
        </span>
        <span className="replay-bar__label">{loading ? 'Loading…' : label}</span>
      </div>
      <input
        type="range"
        className="replay-bar__slider"
        aria-label="Replay position"
        min={startMs}
        max={endMs}
        step={1000}
        value={t}
        disabled={!data}
        onChange={(event) => state.seek(Number(event.target.value))}
      />
      <div className="replay-bar__row">
        <span className="muted">Window:</span>
        {PRESETS.map((minutes) => (
          <button
            key={minutes}
            type="button"
            className="btn btn--ghost btn--small"
            disabled={loading}
            onClick={() => void state.loadLast(minutes)}
          >
            {minutes} min
          </button>
        ))}
        <select
          aria-label="Replay a mission"
          value=""
          disabled={loading || missionOptions.length === 0}
          onChange={(event) => {
            const mission = missions[event.target.value]
            if (mission) void state.loadMission(mission.id, mission.name)
          }}
        >
          <option value="">Mission…</option>
          {missionOptions.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
        {data && (
          <span className="muted">
            {data.tracks.length} tracks · {data.events.length} events
          </span>
        )}
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

/** Topbar switch between the live picture and replay. */
export function ReplayToggle() {
  const enabled = useReplayStore((s) => s.enabled)
  const { open, close } = useReplayStore.getState()
  return (
    <button
      type="button"
      className={`btn btn--small ${enabled ? 'btn--primary' : 'btn--ghost'}`}
      aria-pressed={enabled}
      onClick={enabled ? close : open}
    >
      {enabled ? 'Back to live' : 'Replay'}
    </button>
  )
}
