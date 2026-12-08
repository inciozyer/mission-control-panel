import { useEffect } from 'react'
import { useMap, useMapEvent } from 'react-leaflet'
import { useMissionStore } from '../missions/missionStore'
import { useTrackStore } from '../tracks/trackStore'

/** Pans to a track when it is selected and clears the selection on a map click. */
export function FollowSelection() {
  const map = useMap()
  const selectedId = useTrackStore((state) => state.selectedId)
  const select = useTrackStore((state) => state.select)

  useEffect(() => {
    if (!selectedId) return
    const track = useTrackStore.getState().tracks[selectedId]
    if (track) map.flyTo([track.lat, track.lon], Math.max(map.getZoom(), 13), { duration: 0.8 })
  }, [map, selectedId])

  useMapEvent('click', () => {
    // While a mission is being drawn, clicks add waypoints instead of clearing the selection.
    if (!useMissionStore.getState().draft) select(null)
  })
  return null
}
