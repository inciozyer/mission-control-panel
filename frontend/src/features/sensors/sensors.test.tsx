import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { TrackList } from '../tracks/TrackList'
import { EXTERNAL_RETENTION_MS, isExpired, useTrackStore } from '../tracks/trackStore'
import type { Track } from '../tracks/types'
import { useSensorStore } from './sensorStore'

const track = (id: string, source: string): Track => ({
  id,
  kind: 'target',
  affiliation: 'unknown',
  callsign: id.toUpperCase(),
  lat: 39.9,
  lon: 32.8,
  alt_m: 0,
  heading_deg: 0,
  speed_mps: 1,
  status: 'active',
  source,
  timestamp: '2026-01-01T00:00:00Z',
  schema_version: 1,
})

describe('tracks from external trackers', () => {
  afterEach(() => {
    act(() => useTrackStore.setState({ tracks: {}, trails: {}, seenAt: {} }))
  })

  it('expire after the retention time, simulated tracks never do', () => {
    const now = 1_000_000
    const old = now - EXTERNAL_RETENTION_MS - 1
    expect(isExpired(track('cam-1-7', 'cam-1'), old, now)).toBe(true)
    expect(isExpired(track('cam-1-7', 'cam-1'), now - 5_000, now)).toBe(false)
    expect(isExpired(track('tgt-01', 'simulator'), old, now)).toBe(false)
  })

  it('are marked as camera tracks in the list', () => {
    act(() =>
      useTrackStore.getState().applyMessage({
        type: 'snapshot',
        tracks: [track('cam-1-7', 'cam-1'), track('tgt-01', 'simulator')],
      }),
    )
    render(<TrackList />)
    expect(screen.getAllByText('CAM')).toHaveLength(1)
    expect(screen.getByTitle('Reported by cam-1')).toBeInTheDocument()
  })
})

describe('sensor store', () => {
  it('keeps the latest state of each sensor', () => {
    const sensor = {
      id: 'cam-1',
      name: 'Drone camera',
      lat: 39.9,
      lon: 32.8,
      alt_m: 120,
      heading_deg: 45,
      footprint: null,
    }
    useSensorStore.getState().update(sensor)
    useSensorStore.getState().update({ ...sensor, alt_m: 150 })
    expect(Object.keys(useSensorStore.getState().sensors)).toEqual(['cam-1'])
    expect(useSensorStore.getState().sensors['cam-1'].alt_m).toBe(150)
  })
})
