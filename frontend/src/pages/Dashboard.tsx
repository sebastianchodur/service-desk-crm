import { api, refreshAll, useData, type TicketRow } from '../api'
import { ago, time } from '../format'
import { ROLE, TASK_KIND } from '../labels'
import { Link, Loading, PageHeader, Panel, Priority, SlaText, Status, go, useMeta, useNames } from '../ui'

type Dash = {
  counts: Record<string, number>
  my_tickets: TicketRow[]
  risky: TicketRow[]
  tasks: { id: number; title: string; kind: string; due_at: string; overdue: boolean; company: { id: number; name: string } | null; ticket_id: number | null }[]
  activity: { at: string; actor: string; action: string; summary: string; entity: string; entity_id: number | null }[]
  open_by_department: { department_id: number; count: number }[]
}

export function Dashboard() {
  const meta = useMeta()
  const names = useNames()
  const { data } = useData<Dash>('/dashboard')
  if (!data) return <Loading />
  const c = data.counts
  const now = new Date(meta.now)
  const hour = now.getHours()
  const greet = hour < 10 ? 'Dobré ráno' : hour < 18 ? 'Dobrý deň' : 'Dobrý večer'
  const tiles: [string, number, string, string][] = [
    ['Moje otvorené tikety', c.mine, '', '/tickets'],
    ['Nepridelené', c.unassigned, c.unassigned > 0 ? 'text-warn' : '', '/tickets'],
    ['Po termíne SLA', c.breached, c.breached > 0 ? 'text-alert' : '', '/tickets'],
    ['Blíži sa termín', c.at_risk, c.at_risk > 0 ? 'text-warn' : '', '/tickets'],
    ['Neprečítané e-maily', c.unread_email, '', '/inbox'],
    ['Zmeškané hovory dnes', c.missed_calls_today, c.missed_calls_today > 0 ? 'text-alert' : '', '/calls'],
  ]
  const presetFilters = (i: number) => {
    const f: Record<string, unknown> = { status: ['new', 'open', 'pending', 'on_hold'], scope: 'department' }
    if (i === 0) f.scope = 'mine'
    if (i === 1) f.assignee = 'none'
    if (i === 2) f.sla = 'breached'
    if (i === 3) f.sla = 'at_risk'
    localStorage.setItem('crm.ticketFilters', JSON.stringify(f))
  }
  const toggleTask = async (id: number) => {
    await api(`/tasks/${id}`, { method: 'PATCH', body: { done: true } })
    refreshAll()
  }
  return (
    <div>
      <PageHeader
        title={`${greet}, ${meta.me.name.split(' ')[0]}`}
        sub={`${ROLE[meta.me.role]}, ${names.dept(meta.me.department_id)}${meta.me.team_id ? `, tím ${names.team(meta.me.team_id)}` : ''}. Dnes prišlo ${c.created_today} tiketov a ${c.resolved_today} sa vyriešilo.`}
      />
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {tiles.map(([label, v, cls, to], i) => (
          <a
            key={label}
            href={`#${to}`}
            onClick={() => to === '/tickets' && presetFilters(i)}
            className="rounded border border-line bg-panel px-4 py-3 hover:bg-hover"
          >
            <div className="text-[13px] text-muted">{label}</div>
            <div className={`num text-2xl font-semibold ${cls}`}>{v}</div>
          </a>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="flex min-w-0 flex-col gap-4">
          <TicketList title="Ohrozené SLA" rows={data.risky} empty="Žiadny otvorený tiket nie je po termíne ani tesne pred ním." />
          <TicketList title="Moje tikety podľa termínu" rows={data.my_tickets} empty="Nemáte pridelený žiadny otvorený tiket." />
        </div>
        <div className="flex flex-col gap-4">
          <Panel title="Úlohy na dnes" pad={false} actions={<Link to="/tasks" className="text-[13px] text-muted">Kalendár</Link>}>
            {data.tasks.length === 0 ? (
              <p className="px-4 py-4 text-muted">Na dnes nemáte žiadne úlohy.</p>
            ) : (
              <ul className="divide-y divide-line">
                {data.tasks.map((t) => (
                  <li key={t.id} className="flex items-start gap-3 px-4 py-2">
                    <input type="checkbox" className="mt-1" aria-label={`Splniť ${t.title}`} onChange={() => toggleTask(t.id)} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate">{t.title}</div>
                      <div className="truncate text-[13px] text-muted">
                        {TASK_KIND[t.kind]}, {t.company?.name}
                      </div>
                    </div>
                    <span className={`num shrink-0 text-[13px] ${t.overdue ? 'font-semibold text-alert' : 'text-muted'}`}>
                      {t.overdue && new Date(t.due_at).toDateString() !== now.toDateString() ? ago(t.due_at, now) : time(t.due_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel title="Otvorené podľa oddelení" pad={false}>
            <ul className="divide-y divide-line">
              {data.open_by_department.map((d) => (
                <li key={d.department_id} className="flex justify-between px-4 py-2">
                  {names.dept(d.department_id)}
                  <span className="num">{d.count}</span>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title="Posledná aktivita" pad={false} actions={<Link to="/audit" className="text-[13px] text-muted">Celý audit</Link>}>
            <ul className="divide-y divide-line text-[13px]">
              {data.activity.map((a, i) => (
                <li key={i} className="px-4 py-2">
                  <div className="truncate">
                    {a.entity === 'ticket' && a.entity_id ? <Link to={`/tickets/${a.entity_id}`}>{a.summary}</Link> : a.summary}
                  </div>
                  <div className="text-muted">
                    {a.actor}, {ago(a.at, now)}
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
    </div>
  )
}

function TicketList({ title, rows, empty }: { title: string; rows: TicketRow[]; empty: string }) {
  const names = useNames()
  return (
    <Panel title={title} pad={false}>
      {rows.length === 0 ? (
        <p className="px-4 py-4 text-muted">{empty}</p>
      ) : (
        <table className="w-full text-left">
          <tbody>
            {rows.map((t) => (
              <tr key={t.id} className="cursor-pointer border-b border-line last:border-0 hover:bg-hover" onClick={() => go(`/tickets/${t.id}`)}>
                <td className="w-full max-w-0 px-4 py-2.5">
                  <div className="truncate">
                    <span className="num mr-2 text-muted">{t.number}</span>
                    {t.subject}
                  </div>
                  <div className="truncate text-[13px] text-muted">
                    {t.company?.name}, {names.dept(t.department_id)}, {t.assignee?.name ?? 'nepridelený'}
                  </div>
                </td>
                <td className="hidden whitespace-nowrap px-2 py-2.5 sm:table-cell">
                  <Status s={t.status} />
                </td>
                <td className="hidden whitespace-nowrap px-2 py-2.5 md:table-cell">
                  <Priority p={t.priority} />
                </td>
                <td className="whitespace-nowrap px-4 py-2.5 text-right">
                  <SlaText sla={t.sla} compact />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  )
}
