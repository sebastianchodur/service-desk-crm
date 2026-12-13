import { useContext, useEffect, useRef, useState } from 'react'
import { api, refreshAll, useData, useVersion, type Meta } from './api'
import { ROLE } from './labels'
import { Audit } from './pages/Audit'
import { Calls, DialerHost } from './pages/Calls'
import { Coaching } from './pages/Coaching'
import { Hiring } from './pages/Hiring'
import { Learning } from './pages/Learning'
import { Voice } from './pages/Voice'
import { Companies, CompanyDetail } from './pages/Companies'
import { Contacts } from './pages/Contacts'
import { Dashboard } from './pages/Dashboard'
import { Finance } from './pages/Finance'
import { Inbox } from './pages/Inbox'
import { Knowledge } from './pages/Knowledge'
import { NewTicketHost, openNewTicket } from './pages/NewTicket'
import { Pipeline } from './pages/Pipeline'
import { Reports } from './pages/Reports'
import { Settings } from './pages/Settings'
import { SmsGateway, SmsHost } from './pages/Sms'
import { Tasks } from './pages/Tasks'
import { TicketDetail } from './pages/TicketDetail'
import { Tickets } from './pages/Tickets'
import { Button, Loading, MetaContext, Toasts, go, toast, useRoute } from './ui'

const NAV: [string, string][] = [
  ['dashboard', 'Prehľad'],
  ['tickets', 'Tikety'],
  ['inbox', 'E-maily'],
  ['sms', 'SMS brána'],
  ['calls', 'Hovory'],
  ['voice', 'Hlasová linka'],
  ['companies', 'Firmy'],
  ['contacts', 'Kontakty'],
  ['pipeline', 'Obchod'],
  ['finance', 'Financie'],
  ['coaching', 'Obchodné hovory'],
  ['hiring', 'Nábor'],
  ['learning', 'Zaškolenie'],
  ['tasks', 'Úlohy a kalendár'],
  ['kb', 'Znalostná báza'],
  ['reports', 'Reporty'],
  ['audit', 'Audit'],
  ['settings', 'Nastavenia'],
]

export default function App() {
  const v = useVersion()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [menu, setMenu] = useState(false)
  const route = useRoute()
  const section = route[0] ?? 'dashboard'

  useEffect(() => {
    api<Meta>('/meta').then(setMeta).catch((e: Error) => toast(e.message, true))
  }, [v])
  useEffect(() => setMenu(false), [section, route[1]])

  if (!meta) return <Loading />
  return (
    <MetaContext.Provider value={meta}>
      <div className="flex h-full">
        <Sidebar open={menu} section={section} onClose={() => setMenu(false)} />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar onMenu={() => setMenu(true)} />
          {meta.public_demo && (
            <p className="shrink-0 border-b border-line bg-panel px-3 py-1.5 text-[12px] text-muted sm:px-5">
              Verejné demo s vymyslenými dátami. Vpravo hore sa dá prepnúť na iného používateľa. Zmeny sa zmažú, keď server po nečinnosti zaspí.
            </p>
          )}
          <main className="min-w-0 flex-1 overflow-auto p-3 sm:p-5">
            <Page route={route} />
          </main>
        </div>
      </div>
      <NewTicketHost />
      <DialerHost />
      <SmsHost />
      <Toasts />
    </MetaContext.Provider>
  )
}

function Page({ route }: { route: string[] }) {
  const [section, id] = route
  switch (section) {
    case undefined:
    case 'dashboard':
      return <Dashboard />
    case 'tickets':
      return id ? <TicketDetail id={Number(id)} /> : <Tickets />
    case 'inbox':
      return <Inbox emailId={id ? Number(id) : null} />
    case 'sms':
      return <SmsGateway />
    case 'calls':
      return <Calls />
    case 'voice':
      return <Voice route={route} />
    case 'companies':
      return id ? <CompanyDetail id={Number(id)} /> : <Companies />
    case 'contacts':
      return <Contacts contactId={id ? Number(id) : null} />
    case 'pipeline':
      return <Pipeline />
    case 'finance':
      return <Finance route={route} />
    case 'coaching':
      return <Coaching route={route} />
    case 'hiring':
      return <Hiring route={route} />
    case 'learning':
      return <Learning route={route} />
    case 'tasks':
      return <Tasks />
    case 'kb':
      return <Knowledge articleId={id ? Number(id) : null} />
    case 'reports':
      return <Reports />
    case 'audit':
      return <Audit />
    case 'settings':
      return <Settings tab={id} />
    default:
      return <p className="text-muted">Stránka neexistuje.</p>
  }
}

function Sidebar({ open, section, onClose }: { open: boolean; section: string; onClose: () => void }) {
  const { data } = useData<{ counts: Record<string, number> }>('/dashboard')
  const c = data?.counts
  const badge: Record<string, number | undefined> = { tickets: c?.open, inbox: c?.unread_email, tasks: c?.tasks_overdue }
  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={onClose} />}
      <nav
        className={`fixed inset-y-0 left-0 z-40 flex w-60 shrink-0 flex-col border-r border-line bg-panel transition-transform lg:static lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}
      >
        <div className="flex h-14 items-center gap-2.5 border-b border-line px-4">
          <img src="/favicon.svg" alt="" className="h-7 w-7" />
          <div className="leading-tight">
            <div className="font-semibold">Vektra Servis</div>
            <div className="text-[12px] text-muted">CRM a servisný desk</div>
          </div>
        </div>
        <ul className="flex-1 overflow-auto py-2">
          {NAV.map(([key, label]) => (
            <li key={key}>
              <a
                href={`#/${key}`}
                className={`mx-2 flex items-center justify-between rounded px-3 py-2 ${section === key ? 'bg-field font-semibold' : 'text-[#3a3a38] hover:bg-hover'}`}
              >
                {label}
                {badge[key] ? <span className={`num text-[13px] ${key === 'tasks' ? 'text-alert' : 'text-muted'}`}>{badge[key]}</span> : null}
              </a>
            </li>
          ))}
        </ul>
        <p className="border-t border-line px-4 py-3 text-[12px] leading-snug text-muted">
          Ukážková aplikácia. Firmy, ľudia aj čísla sú vymyslené, nič sa skutočne neodosiela.{' '}
          <a href="/portal" target="_blank" rel="noreferrer" className="underline">
            Zákaznícky portál
          </a>
        </p>
      </nav>
    </>
  )
}

function TopBar({ onMenu }: { onMenu: () => void }) {
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line bg-panel px-3 sm:px-5">
      <button type="button" onClick={onMenu} className="rounded px-2 py-1 text-lg lg:hidden" aria-label="Menu">
        ☰
      </button>
      <GlobalSearch />
      <div className="ml-auto flex items-center gap-2">
        <Button kind="primary" onClick={() => openNewTicket({})}>
          <span className="hidden sm:inline">Nový tiket</span>
          <span className="sm:hidden">+ Tiket</span>
        </Button>
        <UserSwitcher />
      </div>
    </header>
  )
}

type SearchRes = {
  tickets: { id: number; number: string; subject: string; status: string }[]
  companies: { id: number; name: string; city: string }[]
  contacts: { id: number; name: string; company: string; company_id: number }[]
  articles: { id: number; title: string }[]
}

function GlobalSearch() {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const { data } = useData<SearchRes>(q.trim().length >= 2 ? '/search' : null, { q })
  useEffect(() => {
    const h = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])
  const pick = (to: string) => {
    go(to)
    setOpen(false)
    setQ('')
  }
  const groups: [string, { key: string; label: string; sub?: string; to: string }[]][] = data
    ? [
        ['Tikety', data.tickets.map((t) => ({ key: `t${t.id}`, label: `${t.number} ${t.subject}`, to: `/tickets/${t.id}` }))],
        ['Firmy', data.companies.map((c) => ({ key: `c${c.id}`, label: c.name, sub: c.city, to: `/companies/${c.id}` }))],
        ['Kontakty', data.contacts.map((c) => ({ key: `p${c.id}`, label: c.name, sub: c.company, to: `/contacts/${c.id}` }))],
        ['Znalostná báza', data.articles.map((a) => ({ key: `a${a.id}`, label: a.title, to: `/kb/${a.id}` }))],
      ]
    : []
  const any = groups.some(([, items]) => items.length)
  return (
    <div className="relative w-full max-w-md" ref={ref}>
      <input
        value={q}
        onChange={(e) => {
          setQ(e.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        placeholder="Hľadať tiket, firmu, kontakt, článok"
        aria-label="Hľadať"
        className="h-9 w-full rounded border border-line bg-field px-3 outline-none focus:border-ink focus:bg-panel"
      />
      {open && q.trim().length >= 2 && data && (
        <div className="absolute left-0 right-0 z-30 mt-1 max-h-[70vh] overflow-auto rounded border border-line bg-panel py-1 shadow-md">
          {!any && <div className="px-3 py-2 text-muted">Nič sa nenašlo</div>}
          {groups.map(([title, items]) =>
            items.length ? (
              <div key={title}>
                <div className="px-3 pb-1 pt-2 text-[12px] text-muted">{title}</div>
                {items.map((it) => (
                  <button key={it.key} type="button" onClick={() => pick(it.to)} className="block w-full truncate px-3 py-1.5 text-left hover:bg-hover">
                    {it.label}
                    {it.sub && <span className="ml-2 text-muted">{it.sub}</span>}
                  </button>
                ))}
              </div>
            ) : null,
          )}
        </div>
      )}
    </div>
  )
}

function UserSwitcher() {
  const meta = useMetaSafe()
  if (!meta) return null
  const me = meta.me
  const switchTo = (id: string) => {
    localStorage.setItem('crm.agent', id)
    const a = meta.agents.find((x) => String(x.id) === id)
    refreshAll()
    if (a) toast(`Prihlásený ako ${a.name}, ${ROLE[a.role].toLowerCase()}`)
  }
  return (
    <label className="flex items-center gap-2">
      <span className="hidden text-right leading-tight md:block">
        <span className="block font-semibold">{me.name}</span>
        <span className="block text-[12px] text-muted">
          {ROLE[me.role]}, {meta.departments.find((d) => d.id === me.department_id)?.name}
        </span>
      </span>
      <select
        aria-label="Prepnúť používateľa"
        value={me.id}
        onChange={(e) => switchTo(e.target.value)}
        className="h-9 w-28 rounded border border-line bg-panel px-2 sm:w-40"
      >
        {meta.departments.map((d) => (
          <optgroup key={d.id} label={d.name}>
            {meta.agents
              .filter((a) => a.department_id === d.id && a.active)
              .sort((a, b) => (a.role < b.role ? -1 : 1))
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({ROLE[a.role].toLowerCase()})
                </option>
              ))}
          </optgroup>
        ))}
      </select>
    </label>
  )
}

function useMetaSafe() {
  return useContext(MetaContext)
}

