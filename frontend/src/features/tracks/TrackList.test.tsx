import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { makeTrack } from '../../test/fixtures'
import { useTrackStore } from './trackStore'
import { TrackList } from './TrackList'

describe('TrackList', () => {
  beforeEach(() => {
    useTrackStore.setState({ tracks: {}, trails: {}, seenAt: {}, selectedId: null })
  })

  it('shows a waiting message before any data arrives', () => {
    render(<TrackList />)

    expect(screen.getByText('Waiting for live tracks…')).toBeInTheDocument()
  })

  it('groups tracks by kind and selects one on click', () => {
    useTrackStore.getState().applyMessage({
      type: 'snapshot',
      tracks: [makeTrack('uav-01', 39.9), { ...makeTrack('tgt-01', 39.95), kind: 'target' }],
    })
    render(<TrackList />)

    expect(screen.getByRole('region', { name: 'UAVs' })).toHaveTextContent('UAV-01108 km/h · 90°')
    expect(screen.getByRole('region', { name: 'Targets' })).toHaveTextContent('TGT-01')

    fireEvent.click(screen.getByRole('button', { name: /UAV-01/ }))

    expect(useTrackStore.getState().selectedId).toBe('uav-01')
  })
})

describe('TrackList lost tracks', () => {
  it('marks tracks that stopped updating as lost', () => {
    useTrackStore.setState({
      tracks: { 'uav-01': makeTrack('uav-01', 39.9) },
      trails: {},
      seenAt: { 'uav-01': Date.now() - 60_000 },
      selectedId: null,
    })

    render(<TrackList />)

    expect(screen.getByRole('button', { name: /UAV-01/ })).toHaveTextContent('LOST')
  })
})
