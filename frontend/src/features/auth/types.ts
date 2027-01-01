// Mirrors backend/app/schemas/auth.py.

export type Role = 'operator' | 'commander' | 'admin'

export const ROLE_ORDER: Role[] = ['operator', 'commander', 'admin']

export function atLeast(role: Role, minimum: Role): boolean {
  return ROLE_ORDER.indexOf(role) >= ROLE_ORDER.indexOf(minimum)
}

export interface User {
  id: string
  username: string
  display_name: string
  role: Role
  is_active: boolean
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  expires_at: string
  /** Seconds until the access token expires. */
  expires_in: number
  user: User
}
