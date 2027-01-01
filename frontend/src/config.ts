/**
 * Build-time switch for the public demo (backend: DEMO_MODE=true). It only adapts the UI;
 * the limits themselves are enforced by the API.
 */
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'
