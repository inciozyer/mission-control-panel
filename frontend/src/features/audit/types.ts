// Mirrors backend/app/schemas/audit.py.

export type AuditType =
  | 'login_succeeded'
  | 'login_failed'
  | 'logout'
  | 'session_reuse'
  | 'user_created'
  | 'user_renamed'
  | 'user_activated'
  | 'user_deactivated'
  | 'role_changed'
  | 'password_changed'

export interface AuditEntry {
  id: number
  ts: string
  type: AuditType
  actor: string | null
  target: string | null
  address: string | null
  detail: string | null
}
