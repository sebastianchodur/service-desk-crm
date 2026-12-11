import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import type { Meta, Sla } from './api'
import { duration } from './format'
import { PRIORITY, SLA, STATUS } from './labels'

// ---- hash router ----------------------------------------------------------------------------
function subscribeHash(cb: () => void) {
  window.addEventListener('hashchange', cb)
  return () => window.removeEventListener('hashchange', cb)
}
export function useRoute(): string[] {
  const hash = useSyncExternalStore(subscribeHash, () => window.location.hash)
  return hash.replace(/^#\/?/, '').split('?')[0].split('/').filter(Boolean)
}
export function go(path: string) {
  window.location.hash = path
}
export function Link({ to, children, className = '' }: { to: string; children: ReactNode; className?: string }) {
  return (
    <a href={`#${to}`} className={`hover:underline ${className}`}>
      {children}
    </a>
  )
}

// ---- meta context ---------------------------------------------------------------------------
export const MetaContext = createContext<Meta | null>(null)
export function useMeta(): Meta {
  const m = useContext(MetaContext)
  if (!m) throw new Error('meta not loaded')
  return m
}
export function useNames() {
  const m = useMeta()
  const dept = (id: number | null | undefined) => m.departments.find((d) => d.id === id)?.name ?? ''
  const team = (id: number | null | undefined) =>
    m.departments.flatMap((d) => d.teams).find((t) => t.id === id)?.name ?? ''
  const agent = (id: number | null | undefined) => m.agents.find((a) => a.id === id)?.name ?? ''
  return { dept, team, agent }
}

// ---- toasts ---------------------------------------------------------------------------------
type Toast = { id: number; text: string; error?: boolean }
let toasts: Toast[] = []
const toastListeners = new Set<() => void>()
export function toast(text: string, error = false) {
  const t = { id: Date.now() + Math.random(), text, error }
  toasts = [...toasts, t]
  toastListeners.forEach((l) => l())
  setTimeout(() => {
    toasts = toasts.filter((x) => x.id !== t.id)
    toastListeners.forEach((l) => l())
  }, 3500)
}
export function Toasts() {
  const list = useSyncExternalStore(
    (l) => {
      toastListeners.add(l)
      return () => toastListeners.delete(l)
    },
    () => toasts,
  )
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
      {list.map((t) => (
        <div
          key={t.id}
          className={`rounded border bg-panel px-4 py-2.5 text-sm shadow-sm ${t.error ? 'border-alert text-alert' : 'border-line'}`}
        >
          {t.text}
        </div>
      ))}
    </div>
  )
}

// ---- primitives -----------------------------------------------------------------------------
type BtnProps = {
  children: ReactNode
  onClick?: () => void
  kind?: 'primary' | 'default' | 'ghost' | 'danger'
  type?: 'button' | 'submit'
  disabled?: boolean
  className?: string
  title?: string
  small?: boolean
}
export function Button({ children, onClick, kind = 'default', type = 'button', disabled, className = '', title, small }: BtnProps) {
  const k = {
    primary: 'bg-ink text-white border-ink hover:bg-[#333]',
    default: 'bg-panel border-line hover:bg-hover',
    ghost: 'border-transparent hover:bg-field',
    danger: 'bg-panel border-line text-alert hover:bg-hover',
  }[kind]
  return (
    <button
      type={type}
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={`inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded border ${small ? 'px-2 py-1 text-[13px]' : 'px-3 py-1.5'} font-semibold transition-colors disabled:opacity-40 ${k} ${className}`}
    >
      {children}
    </button>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`h-8 rounded border border-line bg-panel px-2.5 outline-none focus:border-ink ${props.className ?? ''}`}
    />
  )
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={`w-full rounded border border-line bg-panel px-2.5 py-2 leading-relaxed outline-none focus:border-ink ${props.className ?? ''}`}
    />
  )
}

export function Select({
  value,
  onChange,
  options,
  placeholder,
  className = '',
  ariaLabel,
}: {
  value: string | number | null | undefined
  onChange: (v: string) => void
  options: [string | number, string][]
  placeholder?: string
  className?: string
  ariaLabel?: string
}) {
  return (
    <select
      aria-label={ariaLabel ?? placeholder}
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value)}
      className={`h-8 rounded border border-line bg-panel px-2 outline-none focus:border-ink ${className}`}
    >
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map(([v, l]) => (
        <option key={v} value={v}>
          {l}
        </option>
      ))}
    </select>
  )
}

/** A filter button that opens a checklist. Shows "Stav (2)" when two values are picked. */
export function MultiPick({
  label,
  values,
  onChange,
  options,
}: {
  label: string
  values: string[]
  onChange: (v: string[]) => void
  options: [string, string][]
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const h = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [open])
  const active = values.length > 0
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className={`h-8 whitespace-nowrap rounded border px-2.5 ${active ? 'border-ink font-semibold' : 'border-line'} bg-panel hover:bg-hover`}
      >
        {label}
        {active ? ` (${values.length})` : ''}
        <span className="ml-1.5 text-muted">▾</span>
      </button>
      {open && (
        <div className="absolute left-0 z-30 mt-1 max-h-80 min-w-52 overflow-auto rounded border border-line bg-panel py-1 shadow-md">
          {options.map(([v, l]) => (
            <label key={v} className="flex cursor-pointer items-center gap-2 px-3 py-1.5 hover:bg-hover">
              <input
                type="checkbox"
                checked={values.includes(v)}
                onChange={() => onChange(values.includes(v) ? values.filter((x) => x !== v) : [...values, v])}
              />
              {l}
            </label>
          ))}
          {active && (
            <button type="button" className="w-full border-t border-line px-3 py-1.5 text-left text-muted hover:bg-hover" onClick={() => onChange([])}>
              Zrušiť výber
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function Field({ label, children, className = '' }: { label: string; children: ReactNode; className?: string }) {
  return (
    <label className={`flex flex-col gap-1 ${className}`}>
      <span className="text-[13px] text-muted">{label}</span>
      {children}
    </label>
  )
}

export function Panel({ title, actions, children, className = '', pad = true }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`rounded border border-line bg-panel ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <h2 className="font-semibold">{title}</h2>
          <div className="flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={pad ? 'p-4' : ''}>{children}</div>
    </section>
  )
}

export function PageHeader({ title, sub, actions }: { title: string; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold">{title}</h1>
        {sub && <p className="mt-0.5 text-muted">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-auto bg-black/30 p-2 sm:p-8" onMouseDown={onClose}>
      <div
        className={`w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} rounded border border-line bg-panel shadow-lg`}
        onMouseDown={(e) => e.stopPropagation()}
        role="dialog"
        aria-label={title}
      >
        <header className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="font-semibold">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Zavrieť" className="px-2 text-lg text-muted hover:text-ink">
            ×
          </button>
        </header>
        <div className="p-4">{children}</div>
      </div>
    </div>
  )
}

export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size))
  return (
    <div className="flex items-center justify-between gap-2 px-4 py-2.5 text-muted">
      <span className="num">
        {total === 0 ? 'Nič sa nenašlo' : `${(page - 1) * size + 1} až ${Math.min(page * size, total)} z ${total}`}
      </span>
      <div className="flex gap-1">
        <Button small kind="ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Predchádzajúca
        </Button>
        <Button small kind="ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Ďalšia
        </Button>
      </div>
    </div>
  )
}

export function Loading() {
  return <div className="p-6 text-muted">Načítavam…</div>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="px-4 py-8 text-center text-muted">{children}</div>
}

export function Tabs<T extends string>({ value, onChange, tabs }: { value: T; onChange: (v: T) => void; tabs: [T, ReactNode][] }) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-line" role="tablist">
      {tabs.map(([v, l]) => (
        <button
          key={v}
          type="button"
          role="tab"
          aria-selected={v === value}
          onClick={() => onChange(v)}
          className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 ${v === value ? 'border-ink font-semibold' : 'border-transparent text-muted hover:text-ink'}`}
        >
          {l}
        </button>
      ))}
    </div>
  )
}

// ---- domain bits ----------------------------------------------------------------------------
export function Priority({ p }: { p: string }) {
  const cls = p === 'urgent' ? 'text-alert font-semibold' : p === 'high' ? 'text-warn font-semibold' : 'text-muted'
  return <span className={cls}>{PRIORITY[p] ?? p}</span>
}

export function Status({ s }: { s: string }) {
  return <span className={s === 'new' ? 'font-semibold' : ''}>{STATUS[s] ?? s}</span>
}

export function SlaText({ sla, compact }: { sla: Sla; compact?: boolean }) {
  const o = sla.overall
  const cls = o === 'breached' ? 'text-alert font-semibold' : o === 'at_risk' ? 'text-warn font-semibold' : 'text-muted'
  const res = sla.resolution
  if (compact) {
    if (o === 'breached' || o === 'at_risk') {
      const clock = sla.first_response.state === o ? sla.first_response : res
      return <span className={`num ${cls}`}>{o === 'breached' ? 'Po termíne' : duration(clock.remaining_min)}</span>
    }
    return <span className={cls}>{SLA[o]}</span>
  }
  return <span className={cls}>{SLA[o]}</span>
}

export function Avatar({ name }: { name: string }) {
  const ini = name
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
  return (
    <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-field text-[12px] font-semibold text-muted">
      {ini}
    </span>
  )
}

export function Tags({ tags }: { tags: string[] }) {
  if (!tags.length) return null
  return <span className="text-[13px] text-muted">{tags.join(', ')}</span>
}
