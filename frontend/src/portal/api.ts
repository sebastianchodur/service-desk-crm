// The customer portal talks only to /api/portal. It is signed in by an HttpOnly cookie,
// never by the agent header the CRM uses.
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'

export class PortalError extends Error {
  status: number
  constructor(msg: string, status: number) {
    super(msg)
    this.status = status
  }
}

let version = 0
const listeners = new Set<() => void>()
export function reload() {
  version += 1
  listeners.forEach((l) => l())
}
function useVersion() {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => version,
  )
}

export async function papi<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/portal${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    let msg = 'Niečo sa nepodarilo. Skúste to prosím znova.'
    try {
      const j = await res.json()
      if (typeof j.detail === 'string') msg = j.detail
      else if (res.status === 422) msg = 'Skontrolujte prosím vyplnené údaje.'
    } catch {
      /* not json */
    }
    throw new PortalError(msg, res.status)
  }
  return res.json() as Promise<T>
}

export function usePortal<T>(path: string) {
  const v = useVersion()
  const [state, setState] = useState<{ data: T | null; error: PortalError | null; path: string }>({ data: null, error: null, path: '' })
  const load = useCallback(() => {
    let live = true
    papi<T>(path)
      .then((data) => {
        if (live) setState({ data, error: null, path })
      })
      .catch((error: PortalError) => {
        if (live) setState({ data: null, error, path })
      })
    return () => {
      live = false
    }
  }, [path])
  useEffect(() => {
    return load()
  }, [load, v])
  const fresh = state.path === path
  return { data: fresh ? state.data : null, error: fresh ? state.error : null }
}

export type Topic = { key: string; label: string; hint: string }
export type Me = {
  contact: { name: string; email: string; phone: string; position: string }
  company: { name: string; address: string; ico: string; tier: string; promise: string }
  contract: { number: string; product: string; end: string } | null
  open_tickets: number
  waiting_for_you: number
  unpaid: { count: number; overdue: number }
  next_service: { model: string; date: string } | null
  topics: Topic[]
  urgency: { key: string; label: string }[]
}
export type Msg = { from: 'us' | 'customer'; who: string; mine: boolean; body: string; at: string }
export type Ticket = {
  number: string
  subject: string
  status: string
  status_text: string
  category: string
  department: string
  created_at: string
  updated_at: string
  promise: string | null
  late: boolean
  equipment: { id: number; model: string; location: string } | null
  satisfaction: number | null
  can_rate: boolean
  can_reply: boolean
  messages?: Msg[]
}
export type Device = {
  id: number
  kind: string
  model: string
  serial: string
  location: string
  installed: string
  warranty_until: string
  in_warranty: boolean
  last_service: string | null
  next_service: string
  service_soon: boolean
  open_tickets: number
}
export type Invoice = { number: string; due: string; paid: boolean; paid_at: string | null; overdue: boolean }
export type Order = { number: string; date: string; summary: string; total: number; status: string; status_text: string; invoice: Invoice | null }
export type Contract = { number: string; product: string; monthly: number; start: string; end: string; status: string; status_text: string }
export type Article = { id: number; title: string; category: string; body: string }
export type Answer = { answered: boolean; text: string; source: { id: number; title: string; body: string } | null }
