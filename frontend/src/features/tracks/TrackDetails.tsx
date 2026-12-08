import { useTrackStore } from './trackStore'
import { mpsToKmh } from './symbols'

export function TrackDetails() {
  const track = useTrackStore((state) =>
    state.selectedId ? state.tracks[state.selectedId] : undefined,
  )
  const select = useTrackStore((state) => state.select)

  if (!track) return null

  const rows: [string, string][] = [
    ['ID', track.id],
    ['Type', `${track.kind} · ${track.affiliation}`],
    ['Position', `${track.lat.toFixed(5)}, ${track.lon.toFixed(5)}`],
    ['Altitude', `${Math.round(track.alt_m)} m`],
    ['Speed', `${mpsToKmh(track.speed_mps)} km/h`],
    ['Heading', `${Math.round(track.heading_deg)}°`],
    ['Source', track.source],
    ['Updated', new Date(track.timestamp).toLocaleTimeString()],
  ]

  return (
    <section className="details" aria-label="Selected track">
      <header className="details__header">
        <h2>{track.callsign}</h2>
        <button type="button" className="details__close" onClick={() => select(null)}>
          Close
        </button>
      </header>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label} className="details__row">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
