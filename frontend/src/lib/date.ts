import { format } from 'date-fns'
import { toZonedTime } from 'date-fns-tz'

const LAGOS_TZ = 'Africa/Lagos'

export function formatDate(utcIso: string): string {
  const zoned = toZonedTime(new Date(utcIso), LAGOS_TZ)
  return format(zoned, 'dd MMM yyyy')
}

export function formatDateTime(utcIso: string): string {
  const zoned = toZonedTime(new Date(utcIso), LAGOS_TZ)
  return format(zoned, 'dd MMM yyyy HH:mm')
}
