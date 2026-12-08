import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HealthStatus } from './HealthStatus'

describe('HealthStatus', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows online when the backend answers', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok', app: 'x', environment: 'test', time: '' })),
    )

    render(<HealthStatus />)

    expect(await screen.findByText('Backend online')).toBeInTheDocument()
  })

  it('shows offline when the backend is unreachable', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('network error'))
    vi.spyOn(console, 'warn').mockImplementation(() => {})

    render(<HealthStatus />)

    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
  })
})
