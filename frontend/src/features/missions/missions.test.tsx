import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MissionDetails } from './MissionsPanel'
import { addPointToDraft, draftProblems, emptyDraft, undoPointInDraft } from './missionStore'
import type { Mission } from './types'

const mission: Mission = {
  id: 'm1',
  name: 'Recon north',
  description: 'Look for vehicles',
  status: 'pending_approval',
  asset_track_id: null,
  route: [
    [39.9, 32.8],
    [39.95, 32.85],
  ],
  zone: null,
  created_by: 'operator',
  reviewed_by: null,
  review_note: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  route_length_m: 6970,
  allowed_actions: ['approve', 'reject'],
  can_edit: false,
  can_delete: false,
}

describe('mission drafts', () => {
  it('adds and removes points for the active drawing mode', () => {
    let draft = addPointToDraft(emptyDraft(), 'route', [1, 2])
    draft = addPointToDraft(draft, 'zone', [3, 4])
    draft = addPointToDraft(draft, null, [5, 6])

    expect(draft.route).toEqual([[1, 2]])
    expect(draft.zone).toEqual([[3, 4]])
    expect(undoPointInDraft(draft, 'zone').zone).toBeNull()
  })

  it('explains what is missing before saving', () => {
    expect(draftProblems(emptyDraft())).toEqual([
      'Name needs at least 3 characters',
      'Click at least 2 waypoints on the map',
    ])
    const ready = { ...emptyDraft(), name: 'Patrol', route: mission.route }
    expect(draftProblems(ready)).toEqual([])
  })
})

describe('MissionDetails', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('offers only the actions the server allows and asks for a rejection reason', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(
        new Response(JSON.stringify({ ...mission, status: 'rejected', allowed_actions: [] })),
      )
    render(<MissionDetails mission={mission} onClose={() => {}} />)

    expect(screen.getByText('2 waypoints · 7.0 km')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Activate' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Reject' }))
    const confirm = screen.getByRole('button', { name: 'Reject mission' })
    expect(confirm).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Reason for rejection'), {
      target: { value: 'Too close to the city' },
    })
    fireEvent.click(confirm)

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled())
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/missions/m1/reject')
    expect(JSON.parse(String(init?.body))).toEqual({ note: 'Too close to the city' })
  })
})
