/**
 * Basemap configuration.
 *
 * Default: OpenStreetMap standard tiles (no API key), darkened with a CSS filter so the
 * symbols stay readable. Any other XYZ provider can be set in ``frontend/.env.local``:
 *
 *   VITE_MAP_TILE_URL=https://example.com/{z}/{x}/{y}.png?key=...
 *   VITE_MAP_TILE_ATTRIBUTION=&copy; Example
 *   VITE_MAP_TILE_DARKEN=false   # turn off the CSS filter for tiles that are already dark
 *
 * OSM tiles are free for light use such as development and demos; see
 * https://operations.osmfoundation.org/policies/tiles/ before heavier use.
 */

const OSM_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

export interface BasemapConfig {
  url: string
  attribution: string
  darken: boolean
  maxZoom: number
}

export function basemapFromEnv(env: Record<string, string | undefined>): BasemapConfig {
  const url = env.VITE_MAP_TILE_URL?.trim() || OSM_URL
  const isDefault = url === OSM_URL
  return {
    url,
    attribution: env.VITE_MAP_TILE_ATTRIBUTION?.trim() || (isDefault ? OSM_ATTRIBUTION : ''),
    darken: env.VITE_MAP_TILE_DARKEN ? env.VITE_MAP_TILE_DARKEN !== 'false' : isDefault,
    maxZoom: 19,
  }
}

export const basemap = basemapFromEnv(import.meta.env)
