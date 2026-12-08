import { describe, expect, it } from 'vitest'
import { basemapFromEnv } from './basemap'

describe('basemapFromEnv', () => {
  it('defaults to darkened OpenStreetMap tiles that need no API key', () => {
    const config = basemapFromEnv({})

    expect(config.url).toContain('tile.openstreetmap.org')
    expect(config.attribution).toContain('OpenStreetMap')
    expect(config.darken).toBe(true)
  })

  it('uses a custom provider without darkening unless asked', () => {
    const config = basemapFromEnv({
      VITE_MAP_TILE_URL: 'https://tiles.example/{z}/{x}/{y}.png',
      VITE_MAP_TILE_ATTRIBUTION: 'Example',
    })

    expect(config).toMatchObject({
      url: 'https://tiles.example/{z}/{x}/{y}.png',
      attribution: 'Example',
      darken: false,
    })
    expect(basemapFromEnv({ VITE_MAP_TILE_URL: 'x', VITE_MAP_TILE_DARKEN: 'true' }).darken).toBe(
      true,
    )
  })
})
