import { describe, expect, it } from 'vitest'
import { makeEvent } from '../../test/fixtures'
import { MAX_EVENTS, mergeEvents } from './eventStore'

describe('mergeEvents', () => {
  it('keeps events newest first without duplicates', () => {
    const a = makeEvent('a', '2026-01-01T10:00:00Z')
    const b = makeEvent('b', '2026-01-01T10:00:05Z')
    const c = makeEvent('c', '2026-01-01T10:00:02Z')

    const merged = mergeEvents([a, b], [c, b])

    expect(merged.map((e) => e.id)).toEqual(['b', 'c', 'a'])
  })

  it('caps the number of events kept', () => {
    const many = Array.from({ length: MAX_EVENTS + 10 }, (_, i) =>
      makeEvent(`e${i}`, new Date(Date.UTC(2026, 0, 1, 0, 0, i)).toISOString()),
    )

    const merged = mergeEvents([], many)

    expect(merged).toHaveLength(MAX_EVENTS)
    expect(merged[0].id).toBe(`e${MAX_EVENTS + 9}`)
  })
})
