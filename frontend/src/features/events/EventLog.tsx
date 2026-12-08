import { eventsUntil } from '../replay/interpolate'
import { useReplayStore } from '../replay/replayStore'
import { useTrackStore } from '../tracks/trackStore'
import type { LogEvent } from '../tracks/types'
import { useEventStore } from './eventStore'

const SEVERITY_LABELS = { info: 'INFO', warning: 'WARN', critical: 'CRIT' } as const

export function EventLog() {
  const replay = useReplayStore((state) => state.enabled)
  return replay ? <ReplayEventLog /> : <LiveEventLog />
}

function LiveEventLog() {
  const events = useEventStore((state) => state.events)
  const select = useTrackStore((state) => state.select)
  return <EventList events={events} onSelect={(event) => event.track_id && select(event.track_id)} />
}

/** In replay the log shows what had happened by the playback time; a click jumps there. */
function ReplayEventLog() {
  const all = useReplayStore((state) => state.data?.events)
  const t = useReplayStore((state) => state.t)
  const select = useTrackStore((state) => state.select)
  const events = all ? eventsUntil(all, t) : []
  return (
    <EventList
      events={events}
      onSelect={(event) => {
        useReplayStore.getState().seek(Date.parse(event.ts))
        if (event.track_id) select(event.track_id)
      }}
      replay
    />
  )
}

function EventList({
  events,
  onSelect,
  replay = false,
}: {
  events: LogEvent[]
  onSelect: (event: LogEvent) => void
  replay?: boolean
}) {
  if (events.length === 0) {
    return <p className="muted">{replay ? 'No events by this time.' : 'No events yet.'}</p>
  }

  return (
    <ol className="event-log" aria-label="Event log">
      {events.map((event) => (
        <li key={event.id}>
          <EventRow event={event} onSelect={() => onSelect(event)} replay={replay} />
        </li>
      ))}
    </ol>
  )
}

function EventRow({
  event,
  onSelect,
  replay,
}: {
  event: LogEvent
  onSelect: () => void
  replay: boolean
}) {
  return (
    <button
      type="button"
      className={`event-row event-row--${event.severity}`}
      onClick={onSelect}
      disabled={!replay && !event.track_id}
      title={replay ? 'Jump to this moment' : event.track_id ? 'Show on map' : undefined}
    >
      <time className="event-row__time" dateTime={event.ts}>
        {new Date(event.ts).toLocaleTimeString([], { hour12: false })}
      </time>
      <span className="event-row__severity">{SEVERITY_LABELS[event.severity]}</span>
      <span className="event-row__message">{event.message}</span>
    </button>
  )
}
