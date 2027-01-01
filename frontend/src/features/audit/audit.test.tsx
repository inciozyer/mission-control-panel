import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuditPanel } from './AuditPanel'
import type { AuditEntry } from './types'

const entry = (id: number, over: Partial<AuditEntry> = {}): AuditEntry => ({
  id,
  ts: '2026-01-01T00:00:00Z',
  type: 'login_succeeded',
  actor: 'operator',
  target: 'operator',
  address: '10.0.0.7',
  detail: null,
  ...over,
})

describe('AuditPanel', () => {
  let answer: AuditEntry[]
  const urls = () => vi.mocked(fetch).mock.calls.map(([url]) => String(url))

  beforeEach(() => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      async () => new Response(JSON.stringify(answer)),
    )
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows who did what to whom', async () => {
    answer = [
      entry(3, {
        type: 'role_changed',
        actor: 'admin',
        detail: 'operator -> commander',
      }),
      entry(2, { type: 'login_failed', actor: null }),
    ]
    render(<AuditPanel publicDemo={false} />)

    expect(await screen.findByText('operator, by admin')).toBeInTheDocument()
    expect(screen.getByText('operator -> commander')).toBeInTheDocument()
    expect(screen.getByText('Failed sign-in')).toBeInTheDocument()
    expect(screen.queryByText(/public demo/)).toBeNull()
  })

  it('filters and loads older entries', async () => {
    answer = Array.from({ length: 50 }, (_, i) => entry(100 - i))
    render(<AuditPanel publicDemo />)
    expect(screen.getByText(/addresses are not recorded/)).toBeInTheDocument()

    fireEvent.click(await screen.findByRole('button', { name: 'Show older' }))
    await vi.waitFor(() => expect(urls()[1]).toContain('before=51'))

    answer = []
    fireEvent.change(screen.getByLabelText('Show'), { target: { value: 'problems' } })
    expect(await screen.findByText('No entries.')).toBeInTheDocument()
    expect(urls()[2]).toContain('type=login_failed&type=session_reuse')
    expect(screen.queryByRole('button', { name: 'Show older' })).toBeNull()
  })
})
