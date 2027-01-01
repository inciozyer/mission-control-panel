import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UsersPanel } from './UsersPanel'

const user = {
  id: 'u1',
  username: 'operator',
  display_name: 'Operator',
  role: 'operator',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
}

describe('UsersPanel', () => {
  beforeEach(() => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify([user])))
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('lets an admin change and add users', async () => {
    render(<UsersPanel readOnly={false} />)

    expect(await screen.findByLabelText('Role of operator')).toBeEnabled()
    expect(screen.getByRole('form', { name: 'New user' })).toBeInTheDocument()
  })

  it('is read-only in the public demo', async () => {
    render(<UsersPanel readOnly />)

    expect(await screen.findByLabelText('Role of operator')).toBeDisabled()
    expect(screen.getByLabelText('operator active')).toBeDisabled()
    expect(screen.queryByRole('form', { name: 'New user' })).toBeNull()
  })
})
