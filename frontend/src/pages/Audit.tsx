import { useState } from 'react'
import { useData, type Ref } from '../api'
import { dateTime } from '../format'
import { Empty, Input, Link, Loading, PageHeader, Pager, Select, useMeta } from '../ui'

type Row = { id: number; at: string; actor: Ref | null; action: string; entity: string; entity_id: number | null; summary: string }

const ENTITY: Record<string, string> = {
  ticket: 'Tiket',
  email: 'E-mail',
  sms: 'SMS',
  call: 'Hovor',
  company: 'Firma',
  contact: 'Kontakt',
  deal: 'Obchod',
  task: 'Úloha',
  article: 'Článok',
  template: 'Šablóna',
  agent: 'Používateľ',
  sla: 'SLA',
  routing: 'Smerovanie',
  view: 'Pohľad',
}

function link(r: Row): string | null {
  if (!r.entity_id) return null
  if (r.entity === 'ticket') return `/tickets/${r.entity_id}`
  if (r.entity === 'company') return `/companies/${r.entity_id}`
  if (r.entity === 'contact') return `/contacts/${r.entity_id}`
  if (r.entity === 'email') return `/inbox/${r.entity_id}`
  if (r.entity === 'article') return `/kb/${r.entity_id}`
  return null
}

export function Audit() {
  const meta = useMeta()
  const [f, setF] = useState({ q: '', actor_id: '', entity: '', action: '', date_from: '' })
  const [page, setPage] = useState(1)
  const up = (p: Partial<typeof f>) => {
    setF({ ...f, ...p })
    setPage(1)
  }
  const { data } = useData<{ items: Row[]; total: number; actions: string[] }>('/audit', { ...f, page })
  return (
    <div>
      <PageHeader title="Audit" sub="Kto, čo a kedy zmenil. Záznamy sa nedajú upraviť ani zmazať." />
      <div className="rounded border border-line bg-panel">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <Input value={f.q} onChange={(e) => up({ q: e.target.value })} placeholder="Hľadať v zázname" className="w-full sm:w-56" aria-label="Hľadať v audite" />
          <Select ariaLabel="Používateľ" value={f.actor_id} onChange={(v) => up({ actor_id: v })} placeholder="Každý používateľ" options={meta.agents.map((a) => [a.id, a.name])} />
          <Select ariaLabel="Objekt" value={f.entity} onChange={(v) => up({ entity: v })} placeholder="Všetky objekty" options={Object.entries(ENTITY)} />
          <Select ariaLabel="Akcia" value={f.action} onChange={(v) => up({ action: v })} placeholder="Všetky akcie" options={(data?.actions ?? []).map((a) => [a, a])} />
          <label className="flex items-center gap-1.5 text-muted">
            Od <Input type="date" value={f.date_from} onChange={(e) => up({ date_from: e.target.value })} />
          </label>
        </div>
        {!data ? (
          <Loading />
        ) : data.items.length === 0 ? (
          <Empty>Žiadne záznamy.</Empty>
        ) : (
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Kedy</th>
                <th className="hidden px-2 py-2 font-normal sm:table-cell">Kto</th>
                <th className="hidden px-2 py-2 font-normal md:table-cell">Akcia</th>
                <th className="px-4 py-2 font-normal">Čo sa stalo</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((r) => {
                const to = link(r)
                return (
                  <tr key={r.id} className="border-b border-line last:border-0">
                    <td className="num whitespace-nowrap px-4 py-2 text-muted">{dateTime(r.at)}</td>
                    <td className="hidden px-2 py-2 sm:table-cell">{r.actor?.name ?? 'systém'}</td>
                    <td className="hidden px-2 py-2 font-mono text-[12px] text-muted md:table-cell">{r.action}</td>
                    <td className="px-4 py-2">{to ? <Link to={to}>{r.summary}</Link> : r.summary}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
        {data && data.total > 0 && <Pager page={page} total={data.total} size={50} onPage={setPage} />}
      </div>
    </div>
  )
}
