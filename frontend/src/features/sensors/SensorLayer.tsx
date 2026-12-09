import { Fragment } from 'react'
import { CircleMarker, Polygon, Tooltip } from 'react-leaflet'
import { useNow } from '../live/useNow'
import { SENSOR_STALE_MS, useSensorStore } from './sensorStore'
import { SENSOR_COLOR } from './types'

/** Camera positions and the ground area each camera sees (its footprint). */
export function SensorLayer() {
  const sensors = useSensorStore((state) => state.sensors)
  const seenAt = useSensorStore((state) => state.seenAt)
  const now = useNow()

  return (
    <>
      {Object.values(sensors).map((sensor) => {
        const stale = now - (seenAt[sensor.id] ?? 0) > SENSOR_STALE_MS
        const opacity = stale ? 0.35 : 1
        return (
          <Fragment key={sensor.id}>
            {sensor.footprint && (
              <Polygon
                positions={sensor.footprint}
                className="sensor-footprint"
                pathOptions={{
                  color: SENSOR_COLOR,
                  weight: 1,
                  dashArray: '3 5',
                  opacity,
                  fillOpacity: stale ? 0.02 : 0.07,
                }}
                interactive={false}
              />
            )}
            <CircleMarker
              center={[sensor.lat, sensor.lon]}
              radius={6}
              className="sensor-marker"
              pathOptions={{ color: SENSOR_COLOR, fillColor: '#0b0f14', fillOpacity: 1, opacity }}
            >
              <Tooltip direction="top">
                {sensor.name || sensor.id} · {Math.round(sensor.alt_m)} m{stale ? ' (no signal)' : ''}
              </Tooltip>
            </CircleMarker>
          </Fragment>
        )
      })}
    </>
  )
}
