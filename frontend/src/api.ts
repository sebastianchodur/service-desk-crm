import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'

type Query = Record<string, string | number | boolean | null | undefined | (string | number)[]>

export function qs(q: Query = {}): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(q)) {
    if (v === undefined || v === null || v === '' || v === false) continue
    if (Array.isArray(v)) v.forEach((x) => p.append(k, String(x)))
    else p.append(k, String(v))
  }
  const s = p.toString()
  return s ? `?${s}` : ''
}

export function currentAgentId(): string | null {
  return localStorage.getItem('crm.agent')
}

export class ApiError extends Error {}

export async function api<T>(path: string, opts: { method?: string; body?: unknown; query?: Query } = {}): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const id = currentAgentId()
  if (id) headers['X-Agent-Id'] = id
  const res = await fetch(`/api${path}${qs(opts.query)}`, {
    method: opts.method ?? 'GET',
    headers,
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  })
  if (!res.ok) {
    let msg = `${res.status}`
    try {
      const j = await res.json()
      msg = typeof j.detail === 'string' ? j.detail : 'Neplatné údaje vo formulári'
    } catch {
      /* not json */
    }
    throw new ApiError(msg)
  }
  return res.json() as Promise<T>
}

// A global version number: every mutation bumps it and every open view reloads.
let version = 0
const listeners = new Set<() => void>()
export function refreshAll() {
  version += 1
  listeners.forEach((l) => l())
}
function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}
export function useVersion() {
  return useSyncExternalStore(subscribe, () => version)
}

export function useData<T>(path: string | null, query?: Query) {
  const v = useVersion()
  const key = path ? `${path}${qs(query)}` : null
  const [state, setState] = useState<{ key: string | null; data: T | null; error: string | null }>({
    key: null,
    data: null,
    error: null,
  })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!key || !path) return
    let alive = true
    api<T>(path, { query })
      .then((data) => alive && setState({ key, data, error: null }))
      .catch((e: Error) => alive && setState((s) => ({ ...s, key, error: e.message })))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, v, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { data: state.data, error: state.error, loading: state.key !== key, reload }
}

// ---- types --------------------------------------------------------------------------------
export type Ref = { id: number; name: string }
export type CompanyRef = { id: number; name: string; tier: string }
export type ContactRef = { id: number; name: string; email: string; phone: string }

export type Agent = {
  id: number
  name: string
  email: string
  phone: string
  role: 'agent' | 'supervisor' | 'manager' | 'admin'
  department_id: number
  team_id: number | null
  active: boolean
  status: string
  languages: string[]
}
export type Department = {
  id: number
  code: string
  name: string
  mailbox: string
  phone: string
  description: string
  categories: string[]
  teams: { id: number; name: string }[]
}
export type Meta = {
  org: string
  now: string
  me: Agent
  visible_departments: number[]
  departments: Department[]
  agents: Agent[]
  tags: string[]
  ai_available: boolean
  public_demo?: boolean
}

export type SlaClock = { due: string; state: string; remaining_min: number | null }
export type Sla = { first_response: SlaClock; resolution: SlaClock; overall: string; calendar?: '24x7' | 'business'; clock_running?: boolean }

export type TicketRow = {
  id: number
  number: string
  subject: string
  status: string
  priority: string
  category: string
  channel: string
  tags: string[]
  company: CompanyRef | null
  contact: ContactRef | null
  department_id: number
  team_id: number | null
  assignee: Ref | null
  created_at: string
  updated_at: string
  resolved_at: string | null
  escalated: boolean
  merged_into_id: number | null
  satisfaction: number | null
  sla: Sla
}

export type TicketDetail = TicketRow & {
  messages: { id: number; kind: string; body: string; attachments: string[]; created_at: string; author: string | null }[]
  first_response_due: string
  resolution_due: string
  first_responded_at: string | null
  merged_children: { id: number; number: string; subject: string }[]
  merged_into?: { id: number; number: string } | null
  emails: { id: number; direction: string; subject: string; created_at: string }[]
  sms: { id: number; direction: string; body: string; status: string; created_at: string }[]
  calls: { id: number; direction: string; outcome: string; duration_s: number; started_at: string; notes: string }[]
  history: { at: string; actor: string; action: string; summary: string }[]
  other_open: { id: number; number: string; subject: string; status: string }[]
}

export type Template = {
  id: number
  channel: string
  name: string
  subject: string
  body: string
  department_id: number | null
  uses: number
}

export type TimelineEvent = {
  type: string
  at: string
  id: number
  title: string
  detail: string
  direction?: string
  outcome?: string
  ticket_id?: number | null
  agent?: string | null
}
