import type { Affiliation, Track, TrackKind } from './types'

// Colours follow the usual friend / hostile / unknown convention of military symbology.
export const AFFILIATION_COLORS: Record<Affiliation, string> = {
  friend: '#4aa3ff',
  hostile: '#ff5a5a',
  unknown: '#f5c84b',
}

export const KIND_LABELS: Record<TrackKind, string> = {
  uav: 'UAVs',
  unit: 'Ground units',
  target: 'Targets',
}

const SHAPES: Record<TrackKind, string> = {
  // Arrowhead that points along the heading.
  uav: '<path d="M14 3 L22 23 L14 18 L6 23 Z" />',
  // Rectangle frame for ground units.
  unit: '<rect x="6" y="9" width="16" height="10" rx="1" />',
  // Diamond frame for targets.
  target: '<path d="M14 5 L23 14 L14 23 L5 14 Z" />',
}

/** HTML for a Leaflet ``divIcon``: symbol, heading line and callsign label. */
export function trackIconHtml(
  track: Pick<Track, 'kind' | 'affiliation' | 'callsign' | 'heading_deg'>,
  selected: boolean,
  lost = false,
): string {
  const color = AFFILIATION_COLORS[track.affiliation]
  const rotateShape = track.kind === 'uav' ? track.heading_deg : 0
  // UAV arrows already show the heading; other symbols get a short heading line.
  const headingLine =
    track.kind === 'uav'
      ? ''
      : `<line x1="14" y1="14" x2="14" y2="1" transform="rotate(${track.heading_deg} 14 14)" />`
  const classes = [
    'track-icon',
    selected ? 'track-icon--selected' : '',
    lost ? 'track-icon--lost' : '',
  ]
    .filter(Boolean)
    .join(' ')

  return `<div class="${classes}" style="--track-color:${color}">
  <svg viewBox="0 0 28 28" width="28" height="28" aria-hidden="true">
    ${headingLine}
    <g transform="rotate(${rotateShape} 14 14)">${SHAPES[track.kind]}</g>
  </svg>
  <span class="track-icon__label">${escapeHtml(track.callsign)}</span>
</div>`
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`)
}

export const mpsToKmh = (mps: number) => Math.round(mps * 3.6)
