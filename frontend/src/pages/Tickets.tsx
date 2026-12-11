import { useState } from 'react'
import { api, refreshAll, useData, type TicketRow } from '../api'
import { ago } from '../format'
import { CHANNEL, OPEN, PRIORITY, SLA, STATUS, TIER } from '../labels'
import { Button, Empty, Input, Loading, MultiPick, PageHeader, Pager, Priority, Select, SlaText, Status, Tags, go, toast, useMeta, useNames } from '../ui'
import { openNewTicket } from './NewTicket'

export type Filters = {
  scope: string
  q: string
  status: string[]
  priority: string[]
  department_id: string[]
  channel: string[]
  assignee: string
  team_id: string
  category: string
  sla: string
  tag: string
  tier: string
  created_from: string
  created_to: string
  sort: string
}

const EMPTY: Filters = {
  scope: 'department',
  q: '',
  status: OPEN,
  priority: [],
  department_id: [],
  channel: [],
  assignee: '',
  team_id: '',
  category: '',
  sla: '',
  tag: '',
  tier: '',
  created_from: '',
  created_to: '',
  sort: '-updated',
}

type ListRes = { items: TicketRow[]; total: number; facets: { status: Record<string, number>; sla: Record<string, number> } }
type View = { id: number; name: string; shared: boolean; filters: Partial<Filters> }

function load(): Filters {
  try {
    return { ...EMPTY, ...JSON.parse(localStorage.getItem('crm.ticketFilters') ?? '{}') }
  } catch {
    return EMPTY
  }
}

export function Tickets() {
  const meta = useMeta()
  const names = useNames()
  const isManager = meta.me.role === 'manager' || meta.me.role === 'admin'
  const [f, setF] = useState<Filters>(load)
  const [page, setPage] = useState(1)
  const [sel, setSel] = useState<number[]>([])
  const [more, setMore] = useState(false)
  const [activeView, setActiveView] = useState<number | null>(null)
  const update = (patch: Partial<Filters>) => {
    const next = { ...f, ...patch }
    setF(next)
    setPage(1)
    setSel([])
    setActiveView(null)
    localStorage.setItem('crm.ticketFilters', JSON.stringify(next))
  }
  const { data } = useData<ListRes>('/tickets', { ...f, page, page_size: 25 })
  const { data: views } = useData<View[]>('/views')

  const depts = meta.departments.filter((d) => isManager || d.id === meta.me.department_id)
  const deptForCats = f.department_id.length === 1 ? meta.departments.filter((d) => String(d.id) === f.department_id[0]) : depts
  const categories = [...new Set(deptForCats.flatMap((d) => d.categories))].sort()
  const teams = depts.flatMap((d) => d.teams.map((t) => [t.id, `${t.name} (${d.code})`] as [number, string]))
  const agents = meta.agents.filter((a) => isManager || a.department_id === meta.me.department_id)
  const activeCount =
    f.priority.length + f.department_id.length + f.channel.length + [f.assignee, f.team_id, f.category, f.sla, f.tag, f.tier, f.created_from, f.created_to, f.q].filter(Boolean).length

  const applyView = (v: View) => {
    const next = { ...EMPTY, status: [], ...v.filters } as Filters
    setF(next)
    setPage(1)
    setSel([])
    setActiveView(v.id)
  }
  const saveView = async () => {
    const name = window.prompt('Názov pohľadu')
    if (!name) return
    const shared = isManager && window.confirm('Zdieľať pohľad s celým tímom?')
    const filters = Object.fromEntries(Object.entries(f).filter(([k, v]) => k !== 'sort' && (Array.isArray(v) ? v.length : v)))
    await api('/views', { method: 'POST', body: { name, filters, shared } })
    toast(`Pohľad „${name}“ uložený`)
    refreshAll()
  }
  const deleteView = async (v: View) => {
    if (!window.confirm(`Zmazať pohľad „${v.name}“?`)) return
    await api(`/views/${v.id}`, { method: 'DELETE' })
    refreshAll()
  }

  const items = data?.items ?? []
  const allSel = items.length > 0 && items.every((t) => sel.includes(t.id))
  const statusCounts = data?.facets.status ?? {}

  return (
    <div>
      <PageHeader
        title="Tikety"
        sub={data ? `${data.total} tiketov podľa filtra` : ' '}
        actions={
          <>
            <Button onClick={saveView}>Uložiť pohľad</Button>
            <Button kind="primary" onClick={() => openNewTicket({})}>
              Nový tiket
            </Button>
          </>
        }
      />

      <div className="mb-3 flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-muted">Pohľady</span>
        {(views ?? []).map((v) => (
          <span key={v.id} className={`inline-flex items-center rounded border ${activeView === v.id ? 'border-ink bg-panel font-semibold' : 'border-line bg-panel'}`}>
            <button type="button" className="px-2.5 py-1 hover:bg-hover" onClick={() => applyView(v)} title={v.shared ? 'Zdieľaný pohľad' : 'Môj pohľad'}>
              {v.name}
              {!v.shared && <span className="ml-1 font-normal text-muted">(môj)</span>}
            </button>
            {!v.shared && (
              <button type="button" aria-label={`Zmazať pohľad ${v.name}`} className="border-l border-line px-1.5 py-1 text-muted hover:text-alert" onClick={() => deleteView(v)}>
                ×
              </button>
            )}
          </span>
        ))}
      </div>

      <div className="rounded border border-line bg-panel">
        <div className="flex flex-wrap items-center gap-1 border-b border-line px-3 pt-2">
          {[
            ['mine', 'Moje'],
            ['team', 'Môj tím'],
            ['department', isManager ? 'Všetky oddelenia' : 'Moje oddelenie'],
          ].map(([v, l]) => (
            <button
              key={v}
              type="button"
              onClick={() => update({ scope: v })}
              className={`-mb-px border-b-2 px-3 py-2 ${f.scope === v ? 'border-ink font-semibold' : 'border-transparent text-muted hover:text-ink'}`}
            >
              {l}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <Input value={f.q} onChange={(e) => update({ q: e.target.value })} placeholder="Číslo, predmet alebo firma" className="w-full sm:w-64" aria-label="Hľadať v tiketoch" />
          <MultiPick label="Stav" values={f.status} onChange={(v) => update({ status: v })} options={Object.entries(STATUS)} />
          <MultiPick label="Priorita" values={f.priority} onChange={(v) => update({ priority: v })} options={Object.entries(PRIORITY)} />
          {isManager && <MultiPick label="Oddelenie" values={f.department_id} onChange={(v) => update({ department_id: v, category: '' })} options={depts.map((d) => [String(d.id), d.name])} />}
          <Select
            ariaLabel="Riešiteľ"
            value={f.assignee}
            onChange={(v) => update({ assignee: v })}
            placeholder="Každý riešiteľ"
            options={[['me', 'Ja'], ['none', 'Nepridelené'], ...agents.map((a) => [String(a.id), a.name] as [string, string])]}
          />
          <Select ariaLabel="SLA" value={f.sla} onChange={(v) => update({ sla: v })} placeholder="Každé SLA" options={Object.entries(SLA)} />
          <Button kind="ghost" onClick={() => setMore(!more)}>
            {more ? 'Menej filtrov' : 'Ďalšie filtre'}
          </Button>
          {(activeCount > 0 || f.status.join() !== OPEN.join()) && (
            <Button kind="ghost" onClick={() => update(EMPTY)}>
              Vymazať filtre
            </Button>
          )}
          <div className="ml-auto">
            <Select
              ariaLabel="Zoradiť"
              value={f.sort}
              onChange={(v) => update({ sort: v })}
              options={[
                ['-updated', 'Naposledy zmenené'],
                ['-created', 'Najnovšie'],
                ['created', 'Najstaršie'],
                ['-priority', 'Najvyššia priorita'],
                ['due', 'Najbližší termín SLA'],
                ['-number', 'Číslo tiketu'],
              ]}
            />
          </div>
        </div>
        {more && (
          <div className="flex flex-wrap items-center gap-2 border-b border-line bg-hover p-3">
            <MultiPick label="Kanál" values={f.channel} onChange={(v) => update({ channel: v })} options={Object.entries(CHANNEL)} />
            <Select ariaLabel="Tím" value={f.team_id} onChange={(v) => update({ team_id: v })} placeholder="Všetky tímy" options={teams} />
            <Select ariaLabel="Kategória" value={f.category} onChange={(v) => update({ category: v })} placeholder="Všetky kategórie" options={categories.map((c) => [c, c])} />
            <Select ariaLabel="Štítok" value={f.tag} onChange={(v) => update({ tag: v })} placeholder="Všetky štítky" options={meta.tags.map((t) => [t, t])} />
            <Select ariaLabel="Zmluva" value={f.tier} onChange={(v) => update({ tier: v })} placeholder="Všetky zmluvy" options={Object.entries(TIER)} />
            <label className="flex items-center gap-1.5 text-muted">
              Vytvorené od
              <Input type="date" value={f.created_from} onChange={(e) => update({ created_from: e.target.value })} />
            </label>
            <label className="flex items-center gap-1.5 text-muted">
              do
              <Input type="date" value={f.created_to} onChange={(e) => update({ created_to: e.target.value })} />
            </label>
          </div>
        )}

        <div className="flex flex-wrap gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-[13px] text-muted">
          {Object.keys(STATUS).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => update({ status: f.status.length === 1 && f.status[0] === s ? OPEN : [s] })}
              className={`hover:text-ink ${f.status.length === 1 && f.status[0] === s ? 'font-semibold text-ink' : ''}`}
            >
              {STATUS[s]} <span className="num">{statusCounts[s] ?? 0}</span>
            </button>
          ))}
          <span className="ml-auto">
            Otvorené po termíne <b className="num text-alert">{data?.facets.sla.breached ?? 0}</b>, blíži sa termín{' '}
            <b className="num text-warn">{data?.facets.sla.at_risk ?? 0}</b>
          </span>
        </div>

        {sel.length > 0 && <BulkBar ids={sel} onDone={() => setSel([])} />}

        {!data ? (
          <Loading />
        ) : items.length === 0 ? (
          <Empty>Žiadne tikety pre tento filter.</Empty>
        ) : (
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="w-10 px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label="Vybrať všetky"
                    checked={allSel}
                    onChange={() => setSel(allSel ? [] : items.map((t) => t.id))}
                  />
                </th>
                <th className="px-2 py-2 font-normal">Tiket</th>
                <th className="hidden px-2 py-2 font-normal md:table-cell">Firma</th>
                <th className="hidden px-2 py-2 font-normal lg:table-cell">Oddelenie, riešiteľ</th>
                <th className="hidden px-2 py-2 font-normal sm:table-cell">Stav</th>
                <th className="hidden px-2 py-2 font-normal sm:table-cell">Priorita</th>
                <th className="px-2 py-2 font-normal">SLA</th>
                <th className="hidden px-3 py-2 font-normal xl:table-cell">Zmena</th>
              </tr>
            </thead>
            <tbody>
              {items.map((t) => (
                <tr key={t.id} className={`cursor-pointer border-b border-line last:border-0 hover:bg-hover ${sel.includes(t.id) ? 'bg-hover' : ''}`} onClick={() => go(`/tickets/${t.id}`)}>
                  <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label={`Vybrať ${t.number}`}
                      checked={sel.includes(t.id)}
                      onChange={() => setSel(sel.includes(t.id) ? sel.filter((x) => x !== t.id) : [...sel, t.id])}
                    />
                  </td>
                  <td className="w-full max-w-0 px-2 py-2.5">
                    <div className="truncate">
                      <span className="num mr-2 text-muted">{t.number}</span>
                      <span className={t.status === 'new' ? 'font-semibold' : ''}>{t.subject}</span>
                    </div>
                    <div className="truncate text-[13px] text-muted">
                      {t.category}, {CHANNEL[t.channel]}
                      {t.escalated && ', eskalovaný'}
                      <span className="md:hidden">, {t.company?.name}</span>
                      <span className="sm:hidden">
                        , {STATUS[t.status].toLowerCase()}, {PRIORITY[t.priority].toLowerCase()}
                      </span>
                      {t.tags.length > 0 && (
                        <span className="hidden xl:inline">
                          {', '}
                          <Tags tags={t.tags} />
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="hidden min-w-[180px] max-w-[220px] truncate px-2 py-2.5 md:table-cell">
                    {t.company?.name ?? <span className="text-muted">bez firmy</span>}
                    <div className="truncate text-[13px] text-muted">{t.contact?.name}</div>
                  </td>
                  <td className="hidden whitespace-nowrap px-2 py-2.5 lg:table-cell">
                    {names.dept(t.department_id)}
                    <div className="text-[13px] text-muted">{t.assignee?.name ?? 'nepridelený'}</div>
                  </td>
                  <td className="hidden whitespace-nowrap px-2 py-2.5 sm:table-cell">
                    <Status s={t.status} />
                  </td>
                  <td className="hidden whitespace-nowrap px-2 py-2.5 sm:table-cell">
                    <Priority p={t.priority} />
                  </td>
                  <td className="whitespace-nowrap px-2 py-2.5">
                    <SlaText sla={t.sla} compact />
                  </td>
                  <td className="hidden whitespace-nowrap px-3 py-2.5 text-muted xl:table-cell">{ago(t.updated_at, new Date(meta.now))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data && data.total > 0 && <Pager page={page} total={data.total} size={25} onPage={setPage} />}
      </div>
    </div>
  )
}

function BulkBar({ ids, onDone }: { ids: number[]; onDone: () => void }) {
  const meta = useMeta()
  const run = async (changes: Record<string, unknown>) => {
    const r = await api<{ changed: number }>('/tickets/bulk', { method: 'POST', body: { ids, changes } })
    toast(`Zmenených ${r.changed} z ${ids.length} tiketov`)
    onDone()
    refreshAll()
  }
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line bg-[#f1f4f8] px-3 py-2">
      <b className="mr-1">Vybraté {ids.length}</b>
      <Select ariaLabel="Hromadne zmeniť stav" value="" onChange={(v) => v && run({ status: v })} placeholder="Zmeniť stav" options={Object.entries(STATUS)} />
      <Select ariaLabel="Hromadne zmeniť prioritu" value="" onChange={(v) => v && run({ priority: v })} placeholder="Zmeniť prioritu" options={Object.entries(PRIORITY)} />
      <Select
        ariaLabel="Hromadne prideliť"
        value=""
        onChange={(v) => v && run(v === 'none' ? { unassign: true } : { assignee_id: Number(v) })}
        placeholder="Prideliť"
        options={[['none', 'Nikomu'], ...meta.agents.filter((a) => a.active).map((a) => [String(a.id), a.name] as [string, string])]}
      />
      <Select ariaLabel="Hromadne presunúť" value="" onChange={(v) => v && run({ department_id: Number(v) })} placeholder="Presunúť do oddelenia" options={meta.departments.map((d) => [d.id, d.name])} />
      <Button
        small
        onClick={() => {
          const tag = window.prompt('Pridať štítok')
          if (tag) run({ add_tag: tag.trim() })
        }}
      >
        Pridať štítok
      </Button>
      <Button small kind="ghost" onClick={onDone}>
        Zrušiť výber
      </Button>
    </div>
  )
}
