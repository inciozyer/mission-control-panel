import L from 'leaflet'
import { type RefObject, useEffect, useMemo, useRef, useState } from 'react'
import { Marker, Polyline } from 'react-leaflet'
import { useNow } from '../live/useNow'
import { isExpired, isStale, useTrackStore } from '../tracks/trackStore'
import { AFFILIATION_COLORS, trackIconHtml } from '../tracks/symbols'
import type { LatLon, Track } from '../tracks/types'

/** Updates arrive about once a second; gliding between them looks continuous. */
const MOVE_ANIMATION_MS = 900

export function TrackLayer() {
  const tracks = useTrackStore((state) => state.tracks)
  const trails = useTrackStore((state) => state.trails)
  const selectedId = useTrackStore((state) => state.selectedId)
  const seenAt = useTrackStore((state) => state.seenAt)
  const now = useNow()
  const shown = Object.values(tracks).filter((t) => !isExpired(t, seenAt[t.id], now))

  return (
    <>
      {shown.map((track) => (
        <Polyline
          key={`trail-${track.id}`}
          positions={trails[track.id] ?? []}
          pathOptions={{
            color: AFFILIATION_COLORS[track.affiliation],
            weight: track.id === selectedId ? 3 : 2,
            opacity: track.id === selectedId ? 0.9 : 0.45,
            dashArray: track.kind === 'target' ? '4 6' : undefined,
          }}
          interactive={false}
        />
      ))}
      {shown.map((track) => (
        <TrackMarker
          key={track.id}
          track={track}
          selected={track.id === selectedId}
          lost={isStale(seenAt[track.id], now)}
        />
      ))}
    </>
  )
}

function TrackMarker({
  track,
  selected,
  lost,
}: {
  track: Track
  selected: boolean
  lost: boolean
}) {
  const markerRef = useRef<L.Marker>(null)
  const select = useTrackStore((state) => state.select)
  // Position is driven imperatively below, so only the first value is passed to <Marker>.
  const [initialPosition] = useState<LatLon>([track.lat, track.lon])

  // Rebuild the icon only when something drawn on it changes, not on every position update.
  const { kind, affiliation, callsign } = track
  const heading = Math.round(track.heading_deg)
  const icon = useMemo(
    () =>
      L.divIcon({
        className: 'track-marker',
        html: trackIconHtml({ kind, affiliation, callsign, heading_deg: heading }, selected, lost),
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      }),
    [kind, affiliation, callsign, heading, selected, lost],
  )

  useAnimatedPosition(markerRef, [track.lat, track.lon])

  return (
    <Marker
      ref={markerRef}
      position={initialPosition}
      icon={icon}
      zIndexOffset={selected ? 1000 : 0}
      title={track.callsign}
      eventHandlers={{
        click: (event) => {
          L.DomEvent.stopPropagation(event)
          select(track.id)
        },
      }}
    />
  )
}

function useAnimatedPosition(markerRef: RefObject<L.Marker | null>, [lat, lon]: LatLon) {
  useEffect(() => {
    const marker = markerRef.current
    if (!marker) return
    const from = marker.getLatLng()
    const start = performance.now()
    let frame = 0

    const animate = (now: number) => {
      const t = Math.min((now - start) / MOVE_ANIMATION_MS, 1)
      marker.setLatLng([from.lat + (lat - from.lat) * t, from.lng + (lon - from.lng) * t])
      if (t < 1) frame = requestAnimationFrame(animate)
    }
    frame = requestAnimationFrame(animate)
    return () => cancelAnimationFrame(frame)
  }, [markerRef, lat, lon])
}
