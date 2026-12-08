import L from 'leaflet'
import { useMemo } from 'react'
import { Marker, Polyline } from 'react-leaflet'
import { AFFILIATION_COLORS, trackIconHtml } from '../tracks/symbols'
import { useTrackStore } from '../tracks/trackStore'
import { positionAt, trailAt } from './interpolate'
import { useReplayStore } from './replayStore'
import type { ReplayTrack } from './types'

/** Recorded tracks drawn at the current playback time. Replaces the live layer in replay. */
export function ReplayLayer() {
  const data = useReplayStore((state) => state.data)
  const t = useReplayStore((state) => state.t)
  const selectedId = useTrackStore((state) => state.selectedId)
  if (!data) return null

  return (
    <>
      {data.tracks.map((track) => (
        <ReplayTrackShape key={track.id} track={track} t={t} selected={track.id === selectedId} />
      ))}
    </>
  )
}

function ReplayTrackShape({
  track,
  t,
  selected,
}: {
  track: ReplayTrack
  t: number
  selected: boolean
}) {
  const select = useTrackStore((state) => state.select)
  const position = positionAt(track, t)
  const heading = position ? Math.round(position.heading_deg) : 0
  const { kind, affiliation, callsign } = track
  const icon = useMemo(
    () =>
      L.divIcon({
        className: 'track-marker',
        html: trackIconHtml({ kind, affiliation, callsign, heading_deg: heading }, selected),
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      }),
    [kind, affiliation, callsign, heading, selected],
  )
  if (!position) return null

  return (
    <>
      <Polyline
        positions={trailAt(track, t)}
        pathOptions={{
          color: AFFILIATION_COLORS[affiliation],
          weight: selected ? 3 : 2,
          opacity: selected ? 0.9 : 0.45,
          dashArray: kind === 'target' ? '4 6' : undefined,
        }}
        interactive={false}
      />
      <Marker
        position={[position.lat, position.lon]}
        icon={icon}
        title={callsign}
        zIndexOffset={selected ? 1000 : 0}
        eventHandlers={{
          click: (event) => {
            L.DomEvent.stopPropagation(event)
            select(track.id)
          },
        }}
      />
    </>
  )
}
