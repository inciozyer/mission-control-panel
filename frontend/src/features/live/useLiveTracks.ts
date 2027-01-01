import { useEffect } from 'react'
import { useAuthStore } from '../auth/authStore'
import { fetchRecentEvents } from '../events/api'
import { geofencesApi } from '../geofences/api'
import { useGeofenceStore } from '../geofences/geofenceStore'
import { useEventStore } from '../events/eventStore'
import { missionsApi } from '../missions/api'
import { useMissionStore } from '../missions/missionStore'
import { fetchSensors, useSensorStore } from '../sensors/sensorStore'
import { useTrackStore } from '../tracks/trackStore'
import type { LiveMessage } from '../tracks/types'
import { connectLive, liveUrl } from './liveSocket'

/** Keeps tracks, events, missions and restricted areas in sync with the backend's /ws/live stream. */
export function useLiveTracks() {
  const userId = useAuthStore((state) => state.user?.id)

  useEffect(() => {
    if (!userId) return
    const { applyMessage, setConnection } = useTrackStore.getState()
    const addEvents = useEventStore.getState().add
    const missions = useMissionStore.getState()
    const geofences = useGeofenceStore.getState()
    const sensors = useSensorStore.getState()

    const loadHistory = () => {
      // On every (re)connect: catch up on events and missions changed while we were away.
      fetchRecentEvents()
        .then(addEvents)
        .catch((error: unknown) => console.warn(error))
      missionsApi
        .list()
        .then(missions.setAll)
        .catch((error: unknown) => console.warn(error))
      geofencesApi
        .list()
        .then(geofences.setAll)
        .catch((error: unknown) => console.warn(error))
      fetchSensors()
        .then(sensors.setAll)
        .catch((error: unknown) => console.warn(error))
    }

    const onMessage = (message: LiveMessage) => {
      if (message.type === 'event') {
        addEvents([message.event])
      } else if (message.type === 'mission') {
        if (message.change === 'delete') {
          missions.remove(message.mission.id)
        } else {
          // Re-read it: the server tells each user which actions they may take.
          missionsApi
            .get(message.mission.id)
            .then(missions.upsert)
            .catch((error: unknown) => console.warn(error))
        }
      } else if (message.type === 'sensor') {
        sensors.update(message.sensor)
      } else if (message.type === 'geofence') {
        if (message.change === 'delete') geofences.remove(message.geofence.id)
        else geofences.upsert(message.geofence)
      } else {
        applyMessage(message)
      }
    }

    setConnection('connecting')
    const connection = connectLive(
      {
        onMessage,
        onOpen: () => {
          setConnection('open')
          loadHistory()
        },
        onClose: () => setConnection('reconnecting'),
        onUnauthorized: async () => (await useAuthStore.getState().renew()) !== 'ended',
      },
      { url: () => liveUrl(useAuthStore.getState().token ?? '') },
    )
    const stopWatching = useAuthStore.subscribe((state, previous) => {
      if (state.token && state.token !== previous.token) connection.renewToken(state.token)
    })
    return () => {
      stopWatching()
      connection.close()
    }
  }, [userId])
}
