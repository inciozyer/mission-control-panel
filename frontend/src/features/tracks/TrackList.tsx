import { useNow } from '../live/useNow'
import { isExpired, isStale, useTrackStore } from './trackStore'
import { AFFILIATION_COLORS, KIND_LABELS, mpsToKmh } from './symbols'
import type { Track, TrackKind } from './types'

const KIND_ORDER: TrackKind[] = ['uav', 'unit', 'target']

export function TrackList() {
  const tracks = useTrackStore((state) => state.tracks)
  const selectedId = useTrackStore((state) => state.selectedId)
  const select = useTrackStore((state) => state.select)
  const seenAt = useTrackStore((state) => state.seenAt)
  const now = useNow()
  const all = Object.values(tracks).filter((t) => !isExpired(t, seenAt[t.id], now))

  if (all.length === 0) {
    return <p className="muted">Waiting for live tracks…</p>
  }

  return (
    <>
      {KIND_ORDER.map((kind) => {
        const group = all
          .filter((track) => track.kind === kind)
          .sort((a, b) => a.callsign.localeCompare(b.callsign))
        if (group.length === 0) return null
        return (
          <section key={kind} aria-label={KIND_LABELS[kind]}>
            <h2>
              {KIND_LABELS[kind]} <span className="count">{group.length}</span>
            </h2>
            <ul className="track-list">
              {group.map((track) => (
                <li key={track.id}>
                  <TrackRow
                    track={track}
                    selected={track.id === selectedId}
                    lost={isStale(seenAt[track.id], now)}
                    onSelect={() => select(track.id === selectedId ? null : track.id)}
                  />
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </>
  )
}

function TrackRow({
  track,
  selected,
  lost,
  onSelect,
}: {
  track: Track
  selected: boolean
  lost: boolean
  onSelect: () => void
}) {
  return (
    <button
      type="button"
      className={`track-row${selected ? ' track-row--selected' : ''}${lost ? ' track-row--lost' : ''}`}
      aria-pressed={selected}
      onClick={onSelect}
    >
      <span
        className="track-row__dot"
        style={{ background: AFFILIATION_COLORS[track.affiliation] }}
        aria-hidden="true"
      />
      <span className="track-row__callsign">{track.callsign}</span>
      {track.source !== 'simulator' && (
        <span className="tag tag--sensor" title={`Reported by ${track.source}`}>
          CAM
        </span>
      )}
      <span className="track-row__meta">
        {lost ? (
          <span className="tag tag--lost">LOST</span>
        ) : (
          `${mpsToKmh(track.speed_mps)} km/h · ${Math.round(track.heading_deg)}°`
        )}
      </span>
    </button>
  )
}
