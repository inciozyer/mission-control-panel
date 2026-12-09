import 'leaflet/dist/leaflet.css'
import { MapContainer, ScaleControl, TileLayer } from 'react-leaflet'
import type { LatLngTuple } from 'leaflet'
import { GeofenceLayer } from '../geofences/GeofenceLayer'
import { MissionLayer } from '../missions/MissionLayer'
import { SensorLayer } from '../sensors/SensorLayer'
import { ReplayBar } from '../replay/ReplayBar'
import { ReplayLayer } from '../replay/ReplayLayer'
import { useReplayStore } from '../replay/replayStore'
import { basemap } from './basemap'
import { FollowSelection } from './FollowSelection'
import { TrackLayer } from './TrackLayer'

// Demo area: Ankara. All data in this project is synthetic.
const DEFAULT_CENTER: LatLngTuple = [39.9208, 32.8541]
const DEFAULT_ZOOM = 11

export function MapView() {
  const replay = useReplayStore((state) => state.enabled)
  return (
    <div className="map-area">
      <MapContainer center={DEFAULT_CENTER} zoom={DEFAULT_ZOOM} className="map" zoomControl>
      <TileLayer
        url={basemap.url}
        attribution={basemap.attribution}
        maxZoom={basemap.maxZoom}
        className={basemap.darken ? 'basemap--darkened' : undefined}
      />
      <ScaleControl position="bottomleft" />
      <GeofenceLayer />
      {!replay && <SensorLayer />}
      <MissionLayer />
      {replay ? <ReplayLayer /> : <TrackLayer />}
      {!replay && <FollowSelection />}
    </MapContainer>
      {replay && <ReplayBar />}
    </div>
  )
}
