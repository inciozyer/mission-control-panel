import type { LatLon } from '../tracks/types'

// Mirrors backend/app/schemas/mission.py and the MissionView response.

export type MissionStatus =
  | 'draft'
  | 'pending_approval'
  | 'approved'
  | 'rejected'
  | 'active'
  | 'completed'
  | 'aborted'

export type MissionAction = 'submit' | 'approve' | 'reject' | 'activate' | 'complete' | 'abort'

export interface Mission {
  id: string
  name: string
  description: string
  status: MissionStatus
  asset_track_id: string | null
  route: LatLon[]
  zone: LatLon[] | null
  created_by: string
  reviewed_by: string | null
  review_note: string | null
  created_at: string
  updated_at: string
  route_length_m: number
  allowed_actions: MissionAction[]
  can_edit: boolean
  can_delete: boolean
}

export interface MissionInput {
  name: string
  description: string
  asset_track_id: string | null
  route: LatLon[]
  zone: LatLon[] | null
}

/** Live notification; the client re-reads the mission to get its own allowed actions. */
export interface MissionChangeMessage {
  type: 'mission'
  change: 'upsert' | 'delete'
  mission: Omit<Mission, 'allowed_actions' | 'can_edit' | 'can_delete'>
}

export const STATUS_LABELS: Record<MissionStatus, string> = {
  draft: 'Draft',
  pending_approval: 'Awaiting approval',
  approved: 'Approved',
  rejected: 'Rejected',
  active: 'Active',
  completed: 'Completed',
  aborted: 'Aborted',
}

export const STATUS_COLORS: Record<MissionStatus, string> = {
  draft: '#8a98a8',
  pending_approval: '#eab308',
  approved: '#4aa3ff',
  rejected: '#ef4444',
  active: '#22c55e',
  completed: '#64748b',
  aborted: '#b45353',
}

export const ACTION_LABELS: Record<MissionAction, string> = {
  submit: 'Submit for approval',
  approve: 'Approve',
  reject: 'Reject',
  activate: 'Activate',
  complete: 'Mark completed',
  abort: 'Abort',
}
