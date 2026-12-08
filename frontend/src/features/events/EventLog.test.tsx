import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { makeEvent } from '../../test/fixtures'
import { useTrackStore } from '../tracks/trackStore'
import { EventLog } from './EventLog'
import { useEventStore } from './eventStore'

describe('EventLog', () => {
  beforeEach(() => {
    useEventStore.getState().clear()
    useTrackStore.setState({ selectedId: null })
  })

  it('shows events with severity and selects the related track on click', () => {
    useEventStore.getState().add([
      { ...makeEvent('1', '2026-01-01T10:00:00Z'), message: 'New uav track KARTAL-1' },
      {
        ...makeEvent('2', '2026-01-01T10:00:05Z'),
        severity: 'critical',
        type: 'proximity_alert',
        message: 'T-01 is 1.2 km from ALFA-1',
        track_id: 'tgt-01',
      },
    ])

    render(<EventLog />)

    const alert = screen.getByRole('button', { name: /T-01 is 1.2 km from ALFA-1/ })
    expect(alert).toHaveTextContent('CRIT')
    expect(screen.getAllByRole('listitem')).toHaveLength(2)

    fireEvent.click(alert)

    expect(useTrackStore.getState().selectedId).toBe('tgt-01')
  })
})
