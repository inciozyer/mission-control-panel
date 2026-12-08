import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { EventLog } from '../events/EventLog'
import type { LogEvent } from '../tracks/types'
import { eventsUntil, formatDuration, lastIndexAtOrBefore, positionAt, trailAt } from './interpolate'
import { firstDataAt, missionWindow, useReplayStore } from './replayStore'
import type { ReplayTrack } from './types'

const track: ReplayTrack = {
  id: 'uav-01',
  kind: 'uav',
  affiliation: 'friend',
  callsign: 'KARTAL-1',
  points: [
    [1000, 39.9, 32.8, 350, 30],
    [2000, 39.91, 32.82, 10, 40],
    // 10 s gap: the track was not reported in between.
    [12000, 39.95, 32.9, 90, 30],
  ],
}

const event = (id: string, ts: number, type: LogEvent['type'] = 'track_new'): LogEvent => ({
  id,
  ts: new Date(ts).toISOString(),
  type,
  severity: 'info',
  message: `event ${id}`,
  track_id: 'uav-01',
  related_track_id: null,
  lat: null,
  lon: null,
})

describe('replay interpolation', () => {
  it('finds the last point before a time', () => {
    expect(lastIndexAtOrBefore(track.points, 500)).toBe(-1)
    expect(lastIndexAtOrBefore(track.points, 1000)).toBe(0)
    expect(lastIndexAtOrBefore(track.points, 1999)).toBe(0)
    expect(lastIndexAtOrBefore(track.points, 99999)).toBe(2)
  })

  it('interpolates between points, including heading across north', () => {
    const middle = positionAt(track, 1500)!
    expect(middle.lat).toBeCloseTo(39.905)
    expect(middle.lon).toBeCloseTo(32.81)
    expect(middle.heading_deg).toBeCloseTo(0)
    expect(middle.speed_mps).toBeCloseTo(35)
  })

  it('hides a track before it appears, during a gap and after it ends', () => {
    expect(positionAt(track, 500)).toBeNull()
    expect(positionAt(track, 4000)).not.toBeNull()
    expect(positionAt(track, 9000)).toBeNull()
    expect(positionAt(track, 12000)?.lon).toBe(32.9)
    expect(positionAt(track, 20000)).toBeNull()
  })

  it('draws the recent trail and lists events up to the playback time', () => {
    expect(trailAt(track, 2500)).toEqual([
      [39.9, 32.8],
      [39.91, 32.82],
    ])
    const events = [event('a', 1000), event('b', 2000), event('c', 3000)]
    expect(eventsUntil(events, 2500).map((e) => e.id)).toEqual(['b', 'a'])
    expect(formatDuration(65_000)).toBe('01:05')
    expect(formatDuration(3_725_000)).toBe('1:02:05')
  })
})

describe('mission replay window', () => {
  it('pads the mission events and follows a running mission until now', () => {
    const events = [event('a', 600_000), event('b', 900_000)]
    expect(missionWindow(events, 2_000_000, false)).toEqual({ start: 540_000, end: 960_000 })
    expect(missionWindow(events, 2_000_000, true)).toEqual({ start: 540_000, end: 2_000_000 })
    expect(missionWindow([], 0, false)).toBeNull()
  })

  it('starts playback where the recording starts', () => {
    const data = { start: '', end: '', tracks: [track], events: [] }
    expect(firstDataAt(data, 0)).toBe(1000)
    expect(firstDataAt(data, 5000)).toBe(5000)
    expect(firstDataAt({ ...data, tracks: [] }, 42)).toBe(42)
  })

  it('caps the window to two hours', () => {
    const hours = 3_600_000
    const window = missionWindow([event('a', 0)], 5 * hours, true)!
    expect(window.end - window.start).toBe(2 * hours)
  })
})

describe('EventLog in replay', () => {
  afterEach(() => {
    act(() => useReplayStore.setState({ enabled: false, data: null }))
  })

  it('shows events up to the playback time and jumps to an event on click', () => {
    act(() =>
      useReplayStore.setState({
        enabled: true,
        data: {
          start: new Date(0).toISOString(),
          end: new Date(10_000).toISOString(),
          tracks: [track],
          events: [event('a', 1000), event('b', 5000)],
        },
        startMs: 0,
        endMs: 10_000,
        t: 6000,
      }),
    )
    render(<EventLog />)
    expect(screen.getAllByRole('listitem')).toHaveLength(2)

    act(() => useReplayStore.getState().seek(2000))
    expect(screen.getAllByRole('listitem')).toHaveLength(1)

    act(() => useReplayStore.getState().seek(9000))
    fireEvent.click(screen.getByText('event a'))
    expect(useReplayStore.getState().t).toBe(1000)
  })

  it('stops playing at the end and restarts from the beginning on play', () => {
    act(() => useReplayStore.setState({ startMs: 0, endMs: 10_000, t: 9_000, speed: 4, playing: true }))
    useReplayStore.getState().advance(1000)
    expect(useReplayStore.getState()).toMatchObject({ t: 10_000, playing: false })
    useReplayStore.getState().setPlaying(true)
    expect(useReplayStore.getState().t).toBe(0)
  })
})
