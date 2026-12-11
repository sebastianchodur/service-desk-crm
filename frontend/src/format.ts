const DAY = 86400000

export function parse(iso: string): Date {
  return new Date(iso)
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = parse(iso)
  return `${d.getDate()}. ${d.getMonth() + 1}. ${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function date(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = parse(iso)
  return `${d.getDate()}. ${d.getMonth() + 1}. ${d.getFullYear()}`
}

export function time(iso: string): string {
  const d = parse(iso)
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function pad(n: number) {
  return String(n).padStart(2, '0')
}

/** "pred 5 min", "včera 14:20", or a date. `now` is passed in so tests are stable. */
export function ago(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return ''
  const d = parse(iso)
  const diff = now.getTime() - d.getTime()
  const min = Math.round(diff / 60000)
  if (min < 1) return 'teraz'
  if (min < 60) return `pred ${min} min`
  const sameDay = d.toDateString() === now.toDateString()
  if (sameDay) return `dnes ${time(iso)}`
  const y = new Date(now.getTime() - DAY)
  if (d.toDateString() === y.toDateString()) return `včera ${time(iso)}`
  if (diff < 6 * DAY) return `${['ne', 'po', 'ut', 'st', 'št', 'pi', 'so'][d.getDay()]} ${time(iso)}`
  return date(iso)
}

/** Remaining minutes as "2 h 15 min" or "-40 min". */
export function duration(min: number | null): string {
  if (min === null) return ''
  const sign = min < 0 ? '-' : ''
  const m = Math.abs(min)
  if (m < 60) return `${sign}${m} min`
  const h = Math.floor(m / 60)
  if (h < 48) return `${sign}${h} h ${m % 60} min`
  return `${sign}${Math.floor(h / 24)} d ${h % 24} h`
}

export function seconds(s: number): string {
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export function money(v: number, digits = 0): string {
  return `${v.toLocaleString('sk-SK', { minimumFractionDigits: digits, maximumFractionDigits: digits })} €`
}

export function num(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined) return 'bez dát'
  return v.toLocaleString('sk-SK', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function initials(name: string): string {
  return name
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
}

export function localInput(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
