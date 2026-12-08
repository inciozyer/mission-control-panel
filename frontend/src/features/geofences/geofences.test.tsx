import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '../auth/authStore'
import type { User } from '../auth/types'
import { GeofencesPanel } from './GeofencesPanel'
import { geofenceDraftProblems, useGeofenceStore } from './geofenceStore'
import type { Geofence } from './types'

const fence: Geofence = {
  id: 'gf-1',
  name: 'R-1 Restricted area',
  polygon: [
    [39.99, 32.75],
    [39.99, 32.78],
    [40.0, 32.78],
  ],
  active: true,
  created_by: 'admin',
  created_at: '2026-01-01T00:00:00Z',
}

const signIn = (role: User['role']) =>
  act(() =>
    useAuthStore.setState({
      token: 't',
      user: {
        id: role,
        username: role,
        display_name: role,
        role,
        is_active: true,
        created_at: '2026-01-01T00:00:00Z',
      },
    }),
  )

describe('restricted areas', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    act(() => {
      useGeofenceStore.setState({ geofences: {}, draft: null })
      useAuthStore.setState({ token: null, user: null })
    })
  })

  it('explains what a new area still needs', () => {
    expect(geofenceDraftProblems({ name: '', polygon: [] })).toEqual([
      'Name needs at least 3 characters',
      'Click at least 3 corners on the map',
    ])
    expect(geofenceDraftProblems({ name: 'No-fly', polygon: fence.polygon })).toEqual([])
  })

  it('lets operators see but not manage areas', () => {
    signIn('operator')
    act(() => useGeofenceStore.getState().setAll([fence]))
    render(<GeofencesPanel />)

    expect(screen.getByText('R-1 Restricted area')).toBeInTheDocument()
    expect(screen.queryByText('+ New restricted area')).not.toBeInTheDocument()
    expect(screen.queryByText('Disable')).not.toBeInTheDocument()
  })

  it('lets commanders draw, save and disable an area', async () => {
    signIn('commander')
    const saved = { ...fence, id: 'gf-2', name: 'No-fly B' }
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify(saved), { status: 201 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ...saved, active: false })))
    render(<GeofencesPanel />)

    fireEvent.click(screen.getByText('+ New restricted area'))
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'No-fly B' } })
    for (const corner of fence.polygon) act(() => useGeofenceStore.getState().addCorner(corner))
    await act(async () => fireEvent.click(screen.getByText('Save area')))

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/geofences')
    expect(JSON.parse(init!.body as string)).toEqual({ name: 'No-fly B', polygon: fence.polygon })
    expect(useGeofenceStore.getState().draft).toBeNull()

    await act(async () => fireEvent.click(screen.getByText('Disable')))
    expect(useGeofenceStore.getState().geofences['gf-2'].active).toBe(false)
    expect(screen.getByText('Enable')).toBeInTheDocument()
  })
})
