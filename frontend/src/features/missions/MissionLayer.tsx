import { useEffect } from 'react'
import { CircleMarker, Polygon, Polyline, Tooltip, useMap, useMapEvent } from 'react-leaflet'
import { useMissionStore } from './missionStore'
import { type Mission, STATUS_COLORS } from './types'

const VISIBLE_ON_MAP = new Set(['draft', 'pending_approval', 'approved', 'active', 'rejected'])

/** Planned missions on the map, plus the mission currently being drawn. */
export function MissionLayer() {
  const missions = useMissionStore((state) => state.missions)
  const selectedId = useMissionStore((state) => state.selectedId)
  const draft = useMissionStore((state) => state.draft)
  const select = useMissionStore((state) => state.select)

  const shown = Object.values(missions).filter(
    (m) => m.id !== draft?.id && (m.id === selectedId || VISIBLE_ON_MAP.has(m.status)),
  )

  return (
    <>
      {shown.map((mission) => (
        <MissionShape
          key={mission.id}
          mission={mission}
          selected={mission.id === selectedId}
          onSelect={() => select(mission.id)}
        />
      ))}
      {draft && <DraftShape />}
      <PlannerClicks />
    </>
  )
}

function MissionShape({
  mission,
  selected,
  onSelect,
}: {
  mission: Mission
  selected: boolean
  onSelect: () => void
}) {
  const color = STATUS_COLORS[mission.status]
  const handlers = { click: onSelect }
  return (
    <>
      {mission.zone && (
        <Polygon
          positions={mission.zone}
          pathOptions={{ color, weight: 1, fillOpacity: selected ? 0.12 : 0.05, dashArray: '6 4' }}
          eventHandlers={handlers}
        />
      )}
      <Polyline
        positions={mission.route}
        pathOptions={{ color, weight: selected ? 4 : 2, opacity: selected ? 1 : 0.6 }}
        eventHandlers={handlers}
      >
        <Tooltip sticky>{mission.name}</Tooltip>
      </Polyline>
      {selected &&
        mission.route.map((point, index) => (
          <CircleMarker
            key={index}
            center={point}
            radius={5}
            pathOptions={{ color, fillColor: '#0b0f14', fillOpacity: 1, weight: 2 }}
          >
            <Tooltip direction="top" permanent className="waypoint-label">
              {index + 1}
            </Tooltip>
          </CircleMarker>
        ))}
    </>
  )
}

function DraftShape() {
  const draft = useMissionStore((state) => state.draft)!
  const color = '#f5f5f5'
  return (
    <>
      {draft.zone && draft.zone.length > 0 && (
        <Polygon
          positions={draft.zone}
          pathOptions={{ color: '#eab308', weight: 2, fillOpacity: 0.1, dashArray: '6 4' }}
          interactive={false}
        />
      )}
      {draft.route.length > 1 && (
        <Polyline
          positions={draft.route}
          pathOptions={{ color, weight: 3, dashArray: '8 6' }}
          interactive={false}
        />
      )}
      {draft.route.map((point, index) => (
        <CircleMarker
          key={index}
          center={point}
          radius={6}
          pathOptions={{ color, fillColor: '#0b0f14', fillOpacity: 1, weight: 2 }}
          interactive={false}
        >
          <Tooltip direction="top" permanent className="waypoint-label">
            {index + 1}
          </Tooltip>
        </CircleMarker>
      ))}
    </>
  )
}

function PlannerClicks() {
  const map = useMap()
  const drawing = useMissionStore((state) => Boolean(state.draft && state.drawMode))
  useEffect(() => {
    map.getContainer().classList.toggle('map--drawing', drawing)
  }, [map, drawing])

  useMapEvent('click', (event) => {
    const { draft, drawMode, addPoint } = useMissionStore.getState()
    if (draft && drawMode) {
      addPoint([Number(event.latlng.lat.toFixed(6)), Number(event.latlng.lng.toFixed(6))])
    }
  })
  return null
}
