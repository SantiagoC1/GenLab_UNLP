import { api } from './api'

export interface Notification {
  id: number
  study_id: number | null
  message: string
  is_read: boolean
  created_at: string
}

export interface PendingNotifications {
  count: number
}

export function getNotifications(limit = 50, offset = 0): Promise<Notification[]> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })

  return api<Notification[]>(`/avisos?${params.toString()}`)
}

export function getPendingNotifications(): Promise<PendingNotifications> {
  return api<PendingNotifications>('/avisos/pendientes')
}

export function getNotification(notificationId: number): Promise<Notification> {
  return api<Notification>(`/avisos/${notificationId}`)
}
