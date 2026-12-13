import { useState } from 'react'
import { api, refreshAll, useData, type Ref, type TicketRow, type TimelineEvent } from '../api'
import { ago, date, dateTime, money } from '../format'
import { CONTRACT, ORDER, OUTCOME, SMS_STATUS, STAGE, TASK_KIND, TIER } from '../labels'
import { Button, Empty, Field, Input, Link, Loading, Modal, MultiPick, PageHeader, Pager, Panel, Priority, Select, SlaText, Status, Tabs, Textarea, go, toast, useMeta } from '../ui'
import { openDialer } from './Calls'
import { Composer as EmailComposer } from './Inbox'
import { openNewTicket } from './NewTicket'
import { openSms } from './Sms'

const SEGMENTS = ['Reštaurácia', 'Hotel', 'Maloobchod', 'Jedáleň', 'Pekáreň', 'Kaviareň', 'Catering']

type CompanyRow = {
  id: number
  name: string
  ico: string
  city: string
  country: string
  segment: string
  tier: string
  owner: Ref | null
  tags: string[]
  health: number
  employees: number
  website: string
  address: string
  created_at: string
  open_tickets: number
  contacts: number
  pipeline: number
  mrr: number
}

export function healthText(h: number) {
  return h < 50 ? 'rizikový' : h < 75 ? 'priemerný' : 'dobrý'
}

export function Companies() {
  const meta = useMeta()
  const [f, setF] = useState({ q: '', segment: [] as string[], tier: [] as string[], city: '', country: '', owner_id: '', tag: '', health: '', has_open: false, sort: 'name' })
  const [page, setPage] = useState(1)
  const [adding, setAdding] = useState(false)
  const up = (p: Partial<typeof f>) => {
    setF({ ...f, ...p })
    setPage(1)
  }
  const { data } = useData<{ items: CompanyRow[]; total: number; cities: string[]; tags: string[] }>('/companies', { ...f, page })
  const sales = meta.agents.filter((a) => meta.departments.find((d) => d.id === a.department_id)?.code === 'SALES')
  return (
    <div>
      <PageHeader
        title="Firmy"
        sub="Zákazníci so zmluvami, kontaktmi a históriou"
        actions={
          <Button kind="primary" onClick={() => setAdding(true)}>
            Nová firma
          </Button>
        }
      />
      <div className="rounded border border-line bg-panel">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <Input value={f.q} onChange={(e) => up({ q: e.target.value })} placeholder="Názov, IČO alebo mesto" className="w-full sm:w-56" aria-label="Hľadať firmu" />
          <MultiPick label="Segment" values={f.segment} onChange={(v) => up({ segment: v })} options={SEGMENTS.map((s) => [s, s])} />
          <MultiPick label="Zmluva" values={f.tier} onChange={(v) => up({ tier: v })} options={Object.entries(TIER)} />
          <Select ariaLabel="Mesto" value={f.city} onChange={(v) => up({ city: v })} placeholder="Všetky mestá" options={(data?.cities ?? []).map((c) => [c, c])} />
          <Select ariaLabel="Krajina" value={f.country} onChange={(v) => up({ country: v })} placeholder="SK aj CZ" options={[['SK', 'Slovensko'], ['CZ', 'Česko']]} />
          <Select ariaLabel="Obchodník" value={f.owner_id} onChange={(v) => up({ owner_id: v })} placeholder="Každý obchodník" options={sales.map((a) => [a.id, a.name])} />
          <Select ariaLabel="Štítok" value={f.tag} onChange={(v) => up({ tag: v })} placeholder="Všetky štítky" options={(data?.tags ?? []).map((t) => [t, t])} />
          <Select ariaLabel="Stav vzťahu" value={f.health} onChange={(v) => up({ health: v })} placeholder="Každý vzťah" options={[['risk', 'Rizikový (pod 50)'], ['good', 'Dobrý (75 a viac)']]} />
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={f.has_open} onChange={(e) => up({ has_open: e.target.checked })} />
            Len s otvoreným tiketom
          </label>
          <div className="ml-auto">
            <Select
              ariaLabel="Zoradiť"
              value={f.sort}
              onChange={(v) => up({ sort: v })}
              options={[
                ['name', 'Podľa názvu'],
                ['open', 'Najviac otvorených tiketov'],
                ['mrr', 'Najvyšší mesačný príjem'],
                ['health', 'Najrizikovejší vzťah'],
                ['city', 'Podľa mesta'],
              ]}
            />
          </div>
        </div>
        {!data ? (
          <Loading />
        ) : data.items.length === 0 ? (
          <Empty>Žiadna firma nevyhovuje filtru.</Empty>
        ) : (
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Firma</th>
                <th className="hidden px-2 py-2 font-normal md:table-cell">Zmluva</th>
                <th className="hidden px-2 py-2 font-normal lg:table-cell">Obchodník</th>
                <th className="px-2 py-2 text-right font-normal">Otvorené tikety</th>
                <th className="hidden px-2 py-2 text-right font-normal sm:table-cell">Mesačne</th>
                <th className="hidden px-4 py-2 font-normal lg:table-cell">Vzťah</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} className="cursor-pointer border-b border-line last:border-0 hover:bg-hover" onClick={() => go(`/companies/${c.id}`)}>
                  <td className="w-full max-w-0 px-4 py-2.5">
                    <div className="truncate font-semibold">{c.name}</div>
                    <div className="truncate text-[13px] text-muted">
                      {c.segment}, {c.city}
                      {c.tags.length > 0 && `, ${c.tags.join(', ')}`}
                    </div>
                  </td>
                  <td className="hidden px-2 py-2.5 md:table-cell">{TIER[c.tier]}</td>
                  <td className="hidden px-2 py-2.5 lg:table-cell">{c.owner?.name}</td>
                  <td className={`num px-2 py-2.5 text-right ${c.open_tickets >= 3 ? 'font-semibold text-warn' : ''}`}>{c.open_tickets}</td>
                  <td className="num hidden px-2 py-2.5 text-right sm:table-cell">{money(c.mrr)}</td>
                  <td className={`hidden px-4 py-2.5 lg:table-cell ${c.health < 50 ? 'text-alert' : 'text-muted'}`}>
                    <span className="num">{c.health}</span> {healthText(c.health)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data && data.total > 0 && <Pager page={page} total={data.total} size={25} onPage={setPage} />}
      </div>
      {adding && <NewCompany onClose={() => setAdding(false)} />}
    </div>
  )
}

function NewCompany({ onClose }: { onClose: () => void }) {
  const meta = useMeta()
  const [f, setF] = useState({ name: '', ico: '', city: '', country: 'SK', segment: 'Reštaurácia', tier: 'standard', owner_id: String(meta.me.id), address: '', website: '' })
  const save = async () => {
    try {
      const r = await api<{ id: number }>('/companies', { method: 'POST', body: { ...f, owner_id: Number(f.owner_id) } })
      toast(`Firma ${f.name} založená`)
      onClose()
      refreshAll()
      go(`/companies/${r.id}`)
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title="Nová firma" onClose={onClose}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Názov" className="sm:col-span-2">
          <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        </Field>
        <Field label="IČO">
          <Input value={f.ico} onChange={(e) => setF({ ...f, ico: e.target.value })} />
        </Field>
        <Field label="Mesto">
          <Input value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} />
        </Field>
        <Field label="Segment">
          <Select value={f.segment} onChange={(v) => setF({ ...f, segment: v })} options={SEGMENTS.map((s) => [s, s])} />
        </Field>
        <Field label="Zmluva">
          <Select value={f.tier} onChange={(v) => setF({ ...f, tier: v })} options={Object.entries(TIER)} />
        </Field>
        <Field label="Obchodník" className="sm:col-span-2">
          <Select value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} options={meta.agents.map((a) => [a.id, a.name])} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Zrušiť</Button>
        <Button kind="primary" disabled={f.name.length < 2} onClick={save}>
          Založiť
        </Button>
      </div>
    </Modal>
  )
}

// ---- 360° profile ----------------------------------------------------------------------------
type Contact = { id: number; name: string; position: string; email: string; phone: string; preferred_channel: string; is_primary: boolean; sms_opt_in: boolean; portal_access: boolean }
async function setPortal(contactId: number, allowed: boolean) {
  try {
    await api(`/contacts/${contactId}/portal-access`, { method: 'PUT', body: { allowed } })
    toast(allowed ? 'Kontakt sa môže prihlásiť do portálu' : 'Prístup do portálu je zrušený a kontakt odhlásený')
    refreshAll()
  } catch (e) {
    toast((e as Error).message, true)
  }
}

type CompanyFull = CompanyRow & {
  csat: number | null
  tickets_90d: number
  won_value: number
  last_touch: string | null
  contacts: Contact[]
  contracts: { id: number; number: string; product: string; monthly_value: number; start: string; end: string; status: string }[]
  orders: { id: number; number: string; summary: string; total: number; status: string; created_at: string }[]
  equipment: { id: number; model: string; serial: string; location: string; warranty_until: string; next_service_at: string; open_tickets: number }[]
  deals: { id: number; title: string; stage: string; value: number; expected_close: string; owner: Ref | null }[]
  tickets: TicketRow[]
  notes: { id: number; body: string; pinned: boolean; created_at: string; agent: Ref | null }[]
  tasks: { id: number; title: string; due_at: string; kind: string; assignee: Ref | null }[]
  timeline: TimelineEvent[]
}

type Tab = 'timeline' | 'contacts' | 'tickets' | 'deals' | 'contracts' | 'equipment' | 'notes'

export function CompanyDetail({ id }: { id: number }) {
  const meta = useMeta()
  const { data: c } = useData<CompanyFull>(`/companies/${id}`)
  const [tab, setTab] = useState<Tab>('timeline')
  const [mail, setMail] = useState<{ to: string; contact_id: number } | null>(null)
  if (!c || c.id !== id) return <Loading />
  const primary = c.contacts.find((x) => x.is_primary) ?? c.contacts[0]
  const now = new Date(meta.now)
  const facts: [string, string, string][] = [
    ['Otvorené tikety', String(c.open_tickets), c.open_tickets >= 3 ? 'text-warn' : ''],
    ['Tikety za 90 dní', String(c.tickets_90d), ''],
    ['Spokojnosť', c.csat ? `${c.csat.toLocaleString('sk-SK')} z 5` : 'bez hodnotení', c.csat && c.csat < 3.5 ? 'text-alert' : ''],
    ['Mesačne zo zmlúv', money(c.mrr), ''],
    ['Otvorené obchody', money(c.pipeline), ''],
    ['Posledný kontakt', c.last_touch ? ago(c.last_touch, now) : 'nikdy', ''],
  ]
  const editTags = async () => {
    const v = window.prompt('Štítky oddelené čiarkou', c.tags.join(', '))
    if (v === null) return
    await api(`/companies/${c.id}`, { method: 'PATCH', body: { tags: v.split(',').map((x) => x.trim()).filter(Boolean) } })
    refreshAll()
  }
  return (
    <div>
      <div className="mb-1 text-muted">
        <Link to="/companies">Firmy</Link> / {c.name}
      </div>
      <PageHeader
        title={c.name}
        sub={
          <>
            {c.segment}, {c.address}, IČO {c.ico}. Zmluva {TIER[c.tier]}, obchodník {c.owner?.name}. Vzťah{' '}
            <span className={c.health < 50 ? 'text-alert' : ''}>
              {c.health} zo 100, {healthText(c.health)}
            </span>
            .
          </>
        }
        actions={
          <>
            {primary && (
              <>
                <Button onClick={() => openDialer({ phone: primary.phone, contactId: primary.id, contactName: primary.name })}>Zavolať</Button>
                <Button onClick={() => setMail({ to: primary.email, contact_id: primary.id })}>E-mail</Button>
                <Button onClick={() => openSms({ contactId: primary.id, name: primary.name })}>SMS</Button>
              </>
            )}
            <Button kind="primary" onClick={() => openNewTicket({ company_id: c.id, contact_id: primary?.id })}>
              Nový tiket
            </Button>
          </>
        }
      />
      <p className="-mt-2 mb-4 text-[13px] text-muted">
        Štítky {c.tags.length ? c.tags.join(', ') : 'žiadne'}{' '}
        <button type="button" className="underline hover:text-ink" onClick={editTags}>
          upraviť
        </button>
      </p>
      <div className="mb-4 grid grid-cols-2 divide-line rounded border border-line bg-panel sm:grid-cols-3 lg:grid-cols-6 lg:divide-x">
        {facts.map(([l, v, cls]) => (
          <div key={l} className="px-4 py-3">
            <div className="text-[13px] text-muted">{l}</div>
            <div className={`num font-semibold ${cls}`}>{v}</div>
          </div>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section className="min-w-0 rounded border border-line bg-panel">
          <div className="px-4 pt-1">
            <Tabs
              value={tab}
              onChange={setTab}
              tabs={[
                ['timeline', 'Časová os'],
                ['contacts', `Kontakty ${c.contacts.length}`],
                ['tickets', `Tikety ${c.tickets.length}`],
                ['deals', `Obchody ${c.deals.length}`],
                ['contracts', 'Zmluvy a objednávky'],
                ['equipment', `Zariadenia ${c.equipment.length}`],
                ['notes', `Poznámky ${c.notes.length}`],
              ]}
            />
          </div>
          {tab === 'timeline' && <Timeline events={c.timeline} />}
          {tab === 'contacts' && (
            <ul className="divide-y divide-line">
              {c.contacts.map((p) => (
                <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
                  <div>
                    <Link to={`/contacts/${p.id}`} className="font-semibold">
                      {p.name}
                    </Link>
                    <span className="text-muted">
                      , {p.position}
                      {p.is_primary && ', hlavný kontakt'}
                    </span>
                    <div className="text-[13px] text-muted">
                      {p.email}, <span className="num">{p.phone}</span>, preferuje {p.preferred_channel === 'email' ? 'e-mail' : p.preferred_channel === 'phone' ? 'telefón' : 'SMS'}
                      {!p.sms_opt_in && ', nesúhlasí so SMS'}
                      {p.portal_access && ', má prístup do zákazníckeho portálu'}
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <Button small kind="ghost" onClick={() => openDialer({ phone: p.phone, contactId: p.id, contactName: p.name })}>
                      Zavolať
                    </Button>
                    <Button small kind="ghost" onClick={() => setMail({ to: p.email, contact_id: p.id })}>
                      E-mail
                    </Button>
                    <Button small kind="ghost" onClick={() => openSms({ contactId: p.id, name: p.name })}>
                      SMS
                    </Button>
                    <Button small kind="ghost" onClick={() => setPortal(p.id, !p.portal_access)} title="Prístup do zákazníckeho portálu">
                      {p.portal_access ? 'Zrušiť portál' : 'Povoliť portál'}
                    </Button>
                  </div>
                </li>
              ))}
              <AddContact companyId={c.id} />
            </ul>
          )}
          {tab === 'tickets' && (
            <table className="w-full text-left">
              <tbody>
                {c.tickets.map((t) => (
                  <tr key={t.id} className="cursor-pointer border-b border-line last:border-0 hover:bg-hover" onClick={() => go(`/tickets/${t.id}`)}>
                    <td className="w-full max-w-0 px-4 py-2">
                      <div className="truncate">
                        <span className="num mr-2 text-muted">{t.number}</span>
                        {t.subject}
                      </div>
                      <div className="text-[13px] text-muted">{dateTime(t.created_at)}</div>
                    </td>
                    <td className="hidden px-2 py-2 sm:table-cell">
                      <Status s={t.status} />
                    </td>
                    <td className="hidden px-2 py-2 sm:table-cell">
                      <Priority p={t.priority} />
                    </td>
                    <td className="px-4 py-2 text-right">
                      <SlaText sla={t.sla} compact />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {tab === 'deals' && (
            <ul className="divide-y divide-line">
              {c.deals.length === 0 && <Empty>Žiadne obchody.</Empty>}
              {c.deals.map((d) => (
                <li key={d.id} className="flex justify-between gap-2 px-4 py-2.5">
                  <div>
                    <Link to="/pipeline">{d.title}</Link>
                    <div className="text-[13px] text-muted">
                      {STAGE[d.stage]}, uzavretie {date(d.expected_close)}, {d.owner?.name}
                    </div>
                  </div>
                  <span className="num">{money(d.value)}</span>
                </li>
              ))}
            </ul>
          )}
          {tab === 'contracts' && (
            <div className="p-4">
              <h3 className="mb-2 font-semibold">Zmluvy</h3>
              <table className="mb-5 w-full text-left">
                <tbody>
                  {c.contracts.map((k) => (
                    <tr key={k.id} className="border-b border-line">
                      <td className="py-2 pr-2">
                        {k.product}
                        <div className="text-[13px] text-muted">
                          {k.number}, {date(k.start)} až {date(k.end)}
                        </div>
                      </td>
                      <td className={`py-2 pr-2 ${k.status === 'expiring' ? 'font-semibold text-warn' : k.status === 'ended' ? 'text-muted' : ''}`}>{CONTRACT[k.status]}</td>
                      <td className="num py-2 text-right">{money(k.monthly_value)} mesačne</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3 className="mb-2 font-semibold">Objednávky</h3>
              <table className="w-full text-left">
                <tbody>
                  {c.orders.map((o) => (
                    <tr key={o.id} className="border-b border-line last:border-0">
                      <td className="py-2 pr-2">
                        {o.summary}
                        <div className="text-[13px] text-muted">
                          {o.number}, {date(o.created_at)}
                        </div>
                      </td>
                      <td className={`py-2 pr-2 ${o.status === 'returned' ? 'text-alert' : ''}`}>{ORDER[o.status]}</td>
                      <td className="num py-2 text-right">{money(o.total, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {tab === 'equipment' &&
            (c.equipment.length === 0 ? (
              <Empty>Firma u nás nemá evidované zariadenie.</Empty>
            ) : (
              <table className="w-full text-left">
                <tbody className="divide-y divide-line">
                  {c.equipment.map((e) => {
                    const warranty = new Date(e.warranty_until) >= new Date()
                    return (
                      <tr key={e.id}>
                        <td className="px-4 py-2.5">
                          {e.model}
                          <div className="text-[13px] text-muted">
                            {e.location}, {e.serial}
                          </div>
                        </td>
                        <td className={`px-4 py-2.5 ${warranty ? '' : 'text-muted'}`}>{warranty ? `záruka do ${date(e.warranty_until)}` : 'po záruke'}</td>
                        <td className="px-4 py-2.5">prehliadka {date(e.next_service_at)}</td>
                        <td className="px-4 py-2.5 text-right">{e.open_tickets === 1 ? '1 otvorený tiket' : e.open_tickets > 1 ? `${e.open_tickets} otvorené tikety` : ''}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            ))}
          {tab === 'notes' && <Notes companyId={c.id} notes={c.notes} />}
        </section>
        <div className="flex flex-col gap-4">
          <Panel title="Otvorené úlohy" pad={false}>
            {c.tasks.length === 0 ? (
              <p className="px-4 py-3 text-muted">Žiadne.</p>
            ) : (
              <ul className="divide-y divide-line">
                {c.tasks.map((t) => (
                  <li key={t.id} className="px-4 py-2">
                    {t.title}
                    <div className="text-[13px] text-muted">
                      {TASK_KIND[t.kind]}, {dateTime(t.due_at)}, {t.assignee?.name}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          {c.notes.filter((n) => n.pinned).length > 0 && (
            <Panel title="Pripnuté poznámky">
              {c.notes
                .filter((n) => n.pinned)
                .map((n) => (
                  <p key={n.id} className="mb-2 last:mb-0">
                    {n.body}
                    <span className="block text-[13px] text-muted">{n.agent?.name}</span>
                  </p>
                ))}
            </Panel>
          )}
        </div>
      </div>
      {mail && <EmailComposer draft={{ to: mail.to, contact_id: mail.contact_id }} onClose={() => setMail(null)} />}
    </div>
  )
}

const TYPE_LABEL: Record<string, string> = { ticket: 'Tikety', email: 'E-maily', sms: 'SMS', call: 'Hovory', note: 'Poznámky', order: 'Objednávky', deal: 'Obchody' }

export function Timeline({ events }: { events: TimelineEvent[] }) {
  const meta = useMeta()
  const [types, setTypes] = useState<string[]>([])
  const shown = types.length ? events.filter((e) => types.includes(e.type)) : events
  const now = new Date(meta.now)
  const label = (e: TimelineEvent) => {
    switch (e.type) {
      case 'ticket':
        return 'Tiket'
      case 'email':
        return e.direction === 'in' ? 'Prijatý e-mail' : 'Odoslaný e-mail'
      case 'sms':
        return e.direction === 'in' ? 'Prijatá SMS' : `SMS, ${SMS_STATUS[e.detail]?.toLowerCase() ?? e.detail}`
      case 'call':
        return `${e.direction === 'in' ? 'Prichádzajúci' : 'Odchádzajúci'} hovor, ${OUTCOME[e.outcome ?? '']?.toLowerCase() ?? ''}`
      case 'note':
        return 'Poznámka'
      case 'order':
        return 'Objednávka'
      default:
        return 'Obchod'
    }
  }
  const href = (e: TimelineEvent) =>
    e.type === 'ticket' ? `/tickets/${e.id}` : e.type === 'email' ? `/inbox/${e.id}` : e.ticket_id ? `/tickets/${e.ticket_id}` : e.type === 'deal' ? '/pipeline' : null
  return (
    <div>
      <div className="flex flex-wrap gap-2 border-b border-line px-4 py-2.5">
        {Object.entries(TYPE_LABEL).map(([k, l]) => {
          const n = events.filter((e) => e.type === k).length
          if (!n) return null
          const on = types.includes(k)
          return (
            <label key={k} className={`flex cursor-pointer items-center gap-1.5 rounded border px-2 py-0.5 ${on ? 'border-ink' : 'border-line'}`}>
              <input type="checkbox" checked={on} onChange={() => setTypes(on ? types.filter((x) => x !== k) : [...types, k])} />
              {l} <span className="num text-muted">{n}</span>
            </label>
          )
        })}
      </div>
      <ol className="divide-y divide-line">
        {shown.slice(0, 80).map((e) => {
          const to = href(e)
          return (
            <li key={`${e.type}${e.id}`} className="grid grid-cols-[96px_minmax(0,1fr)] gap-3 px-4 py-2.5 sm:grid-cols-[130px_minmax(0,1fr)]">
              <span className="text-[13px] text-muted" title={dateTime(e.at)}>
                {ago(e.at, now)}
              </span>
              <div className="min-w-0">
                <div className="text-[13px] text-muted">
                  {label(e)}
                  {e.agent && `, ${e.agent}`}
                </div>
                <div className="truncate">{to ? <Link to={to}>{e.title}</Link> : e.title}</div>
                {e.type !== 'ticket' && e.type !== 'sms' && e.detail && <div className="line-clamp-2 text-[13px] text-muted">{e.detail}</div>}
              </div>
            </li>
          )
        })}
      </ol>
      {shown.length > 80 && <p className="px-4 py-2 text-[13px] text-muted">Zobrazených 80 najnovších z {shown.length}.</p>}
    </div>
  )
}

function Notes({ companyId, notes }: { companyId: number; notes: CompanyFull['notes'] }) {
  const [body, setBody] = useState('')
  const add = async () => {
    await api('/notes', { method: 'POST', body: { company_id: companyId, body } })
    setBody('')
    toast('Poznámka pridaná')
    refreshAll()
  }
  const pin = async (id: number, pinned: boolean) => {
    await api(`/notes/${id}`, { method: 'PATCH', query: { pinned } })
    refreshAll()
  }
  return (
    <div>
      <div className="flex flex-col gap-2 border-b border-line p-4">
        <Textarea rows={2} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Nová poznámka k firme" />
        <div className="flex justify-end">
          <Button kind="primary" small disabled={!body.trim()} onClick={add}>
            Pridať poznámku
          </Button>
        </div>
      </div>
      <ul className="divide-y divide-line">
        {notes.map((n) => (
          <li key={n.id} className="px-4 py-2.5">
            <p>{n.body}</p>
            <div className="mt-0.5 flex justify-between text-[13px] text-muted">
              <span>
                {n.agent?.name}, {dateTime(n.created_at)}
                {n.pinned && ', pripnutá'}
              </span>
              <button type="button" className="underline hover:text-ink" onClick={() => pin(n.id, !n.pinned)}>
                {n.pinned ? 'Odopnúť' : 'Pripnúť'}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

function AddContact({ companyId }: { companyId: number }) {
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ name: '', position: '', email: '', phone: '', preferred_channel: 'email' })
  if (!open)
    return (
      <li className="px-4 py-2">
        <Button small onClick={() => setOpen(true)}>
          Pridať kontakt
        </Button>
      </li>
    )
  const save = async () => {
    try {
      await api('/contacts', { method: 'POST', body: { ...f, company_id: companyId } })
      toast(`Kontakt ${f.name} pridaný`)
      setOpen(false)
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <li className="grid gap-2 bg-hover px-4 py-3 sm:grid-cols-2">
      <Input placeholder="Meno a priezvisko" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
      <Input placeholder="Pozícia" value={f.position} onChange={(e) => setF({ ...f, position: e.target.value })} />
      <Input placeholder="E-mail" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
      <Input placeholder="Telefón" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
      <div className="flex gap-2 sm:col-span-2">
        <Button small kind="primary" disabled={f.name.length < 3} onClick={save}>
          Uložiť
        </Button>
        <Button small onClick={() => setOpen(false)}>
          Zrušiť
        </Button>
      </div>
    </li>
  )
}
