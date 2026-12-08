import { useEffect } from 'react'
import { CircleMarker, Polygon, Polyline, Tooltip, useMap, useMapEvent } from 'react-leaflet'
import { useGeofenceStore } from './geofenceStore'
import { GEOFENCE_COLOR } from './types'

/** Restricted areas on the map, plus the one being drawn. */
export function GeofenceLayer() {
  const geofences = useGeofenceStore((state) => state.geofences)
  const draft = useGeofenceStore((state) => state.draft)

  return (
    <>
      {Object.values(geofences).map((fence) => (
        <Polygon
          // Leaflet reads className only when a layer is created, so re-create it on toggle.
          key={`${fence.id}-${fence.active}`}
          positions={fence.polygon}
          className={fence.active ? 'geofence' : 'geofence geofence--inactive'}
          pathOptions={
            fence.active
              ? { color: GEOFENCE_COLOR, weight: 2, fillColor: GEOFENCE_COLOR, fillOpacity: 0.14 }
              : { color: '#6b7280', weight: 1, fillOpacity: 0.03, dashArray: '4 6' }
          }
        >
          <Tooltip sticky>
            {fence.name}
            {fence.active ? '' : ' (inactive)'}
          </Tooltip>
        </Polygon>
      ))}
      {draft && draft.polygon.length > 0 && (
        <>
          {draft.polygon.length > 2 ? (
            <Polygon
              positions={draft.polygon}
              pathOptions={{ color: GEOFENCE_COLOR, weight: 2, dashArray: '6 4', fillOpacity: 0.1 }}
              interactive={false}
            />
          ) : (
            <Polyline
              positions={draft.polygon}
              pathOptions={{ color: GEOFENCE_COLOR, weight: 2, dashArray: '6 4' }}
              interactive={false}
            />
          )}
          {draft.polygon.map((point, index) => (
            <CircleMarker
              key={index}
              center={point}
              radius={5}
              pathOptions={{ color: GEOFENCE_COLOR, fillColor: '#0b0f14', fillOpacity: 1 }}
              interactive={false}
            />
          ))}
        </>
      )}
      <CornerClicks />
    </>
  )
}

function CornerClicks() {
  const map = useMap()
  const drawing = useGeofenceStore((state) => state.draft !== null)
  useEffect(() => {
    map.getContainer().classList.toggle('map--drawing-fence', drawing)
  }, [map, drawing])

  useMapEvent('click', (event) => {
    const { draft, addCorner } = useGeofenceStore.getState()
    if (draft) {
      addCorner([Number(event.latlng.lat.toFixed(6)), Number(event.latlng.lng.toFixed(6))])
    }
  })
  return null
}
