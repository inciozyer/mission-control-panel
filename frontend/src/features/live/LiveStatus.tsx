import { useReplayStore } from '../replay/replayStore'
import { useTrackStore } from '../tracks/trackStore'

const LABELS = {
  connecting: 'Connecting…',
  open: 'Live',
  reconnecting: 'Reconnecting…',
} as const

export function LiveStatus() {
  const connection = useTrackStore((state) => state.connection)
  const count = useTrackStore((state) => Object.keys(state.tracks).length)
  const replay = useReplayStore((state) => state.enabled)
  if (replay) {
    return (
      <span className="health health--replay" role="status">
        <span className="health__dot" aria-hidden="true" />
        Replay
      </span>
    )
  }
  const tone = connection === 'open' ? 'online' : connection === 'reconnecting' ? 'offline' : 'checking'

  return (
    <span className={`health health--${tone}`} role="status">
      <span className="health__dot" aria-hidden="true" />
      {LABELS[connection]}
      {connection === 'open' && <span className="muted">· {count} tracks</span>}
    </span>
  )
}
