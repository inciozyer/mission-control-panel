import { describe, expect, it } from 'vitest'
import { makeTrack as track } from '../../test/fixtures'
import { STALE_AFTER_MS, TRAIL_LENGTH, type TrackData, isStale, reduceMessage } from './trackStore'

const empty: TrackData = { tracks: {}, trails: {}, seenAt: {} }

describe('reduceMessage', () => {
  it('adds tracks and starts their trails', () => {
    const state = reduceMessage(empty, { type: 'tracks', tracks: [track('a', 39.9)] })

    expect(state.tracks.a.lat).toBe(39.9)
    expect(state.trails.a).toEqual([[39.9, 32.85]])
  })

  it('updates existing tracks and extends their trails', () => {
    let state = reduceMessage(empty, { type: 'tracks', tracks: [track('a', 39.9)] })
    state = reduceMessage(state, { type: 'tracks', tracks: [track('b', 40)] })
    state = reduceMessage(state, { type: 'tracks', tracks: [track('a', 39.91)] })

    expect(Object.keys(state.tracks).sort()).toEqual(['a', 'b'])
    expect(state.trails.a).toEqual([
      [39.9, 32.85],
      [39.91, 32.85],
    ])
  })

  it('keeps only the most recent trail points', () => {
    let state = empty
    for (let i = 0; i < TRAIL_LENGTH + 5; i++) {
      state = reduceMessage(state, { type: 'tracks', tracks: [track('a', i)] })
    }

    expect(state.trails.a).toHaveLength(TRAIL_LENGTH)
    expect(state.trails.a.at(-1)).toEqual([TRAIL_LENGTH + 4, 32.85])
  })

  it('replaces everything on a snapshot', () => {
    const before = reduceMessage(empty, { type: 'tracks', tracks: [track('old', 1)] })

    const after = reduceMessage(before, { type: 'snapshot', tracks: [track('new', 2)] })

    expect(Object.keys(after.tracks)).toEqual(['new'])
    expect(after.trails.old).toBeUndefined()
  })
})

describe('stale tracks', () => {
  it('records when each track was last seen', () => {
    const state = reduceMessage(empty, { type: 'tracks', tracks: [track('a', 1)] }, 5_000)

    expect(state.seenAt.a).toBe(5_000)
  })

  it('treats a track as lost only after the timeout', () => {
    expect(isStale(1_000, 1_000 + STALE_AFTER_MS)).toBe(false)
    expect(isStale(1_000, 1_001 + STALE_AFTER_MS)).toBe(true)
    expect(isStale(undefined, 1_000_000)).toBe(false)
  })
})
