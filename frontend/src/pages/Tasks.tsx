import { useState } from 'react'
import { api, refreshAll, useData, type CompanyRef, type Ref } from '../api'
import { date, localInput, time } from '../format'
import { PRIORITY, TASK_KIND } from '../labels'
import { Button, Empty, Field, Input, Link, Loading, Modal, PageHeader, Select, Tabs, toast, useMeta } from '../ui'

type Task = {
  id: number
  title: string
  kind: string
  due_at: string
  duration_min: number
  done: boolean
  priority: string
  assignee: Ref | null
  company: CompanyRef | null
  ticket_id: number | null
  deal_id: number | null
  overdue: boolean
}
const DAYS = ['Po', 'Ut', 'St', 'Št', 'Pi', 'So', 'Ne']

function monday(d: Date) {
  const x = new Date(d)
  x.setHours(0, 0, 0, 0)
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7))
  return x
}
function iso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function Tasks() {
  const meta = useMeta()
  const now = new Date(meta.now)
  const [view, setView] = useState<'list' | 'week'>('list')
  const [assignee, setAssignee] = useState('me')
  const [kind, setKind] = useState('')
  const [showDone, setShowDone] = useState(false)
  const [week, setWeek] = useState(() => monday(now))
  const [adding, setAdding] = useState<Date | null>(null)
  const weekEnd = new Date(week)
  weekEnd.setDate(week.getDate() + 6)
  const q = view === 'week' ? { assignee, kind, date_from: iso(week), date_to: iso(weekEnd) } : { assignee, kind, done: showDone ? undefined : false }
  const { data } = useData<{ items: Task[] }>('/tasks', q)

  const toggle = async (t: Task) => {
    await api(`/tasks/${t.id}`, { method: 'PATCH', body: { done: !t.done } })
    toast(t.done ? 'Úloha znovu otvorená' : 'Úloha splnená')
    refreshAll()
  }

  return (
    <div>
      <PageHeader
        title="Úlohy a kalendár"
        actions={
          <Button kind="primary" onClick={() => setAdding(new Date(now.getTime() + 3600000))}>
            Nová úloha
          </Button>
        }
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Select
          ariaLabel="Čie úlohy"
          value={assignee}
          onChange={setAssignee}
          options={[
            ['me', 'Moje úlohy'],
            ['team', 'Môj tím'],
            ['all', 'Všetci'],
            ...meta.agents.map((a) => [String(a.id), a.name] as [string, string]),
          ]}
        />
        <Select ariaLabel="Typ" value={kind} onChange={setKind} placeholder="Všetky typy" options={Object.entries(TASK_KIND)} />
        {view === 'list' && (
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={showDone} onChange={(e) => setShowDone(e.target.checked)} />
            Zobraziť aj splnené
          </label>
        )}
      </div>
      <section className="rounded border border-line bg-panel">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 pt-1">
          <Tabs
            value={view}
            onChange={setView}
            tabs={[
              ['list', 'Zoznam'],
              ['week', 'Týždeň'],
            ]}
          />
          {view === 'week' && (
            <div className="flex items-center gap-1 pb-1">
              <Button small kind="ghost" onClick={() => setWeek(new Date(week.getTime() - 7 * 86400000))}>
                Predchádzajúci
              </Button>
              <Button small kind="ghost" onClick={() => setWeek(monday(now))}>
                Tento týždeň
              </Button>
              <Button small kind="ghost" onClick={() => setWeek(new Date(week.getTime() + 7 * 86400000))}>
                Ďalší
              </Button>
              <span className="num ml-2 text-muted">
                {date(week.toISOString())} až {date(weekEnd.toISOString())}
              </span>
            </div>
          )}
        </div>
        {!data ? <Loading /> : view === 'list' ? <List tasks={data.items} now={now} onToggle={toggle} showAssignee={assignee !== 'me'} /> : <Week tasks={data.items} week={week} now={now} onSlot={setAdding} />}
      </section>
      {adding && <NewTask at={adding} onClose={() => setAdding(null)} />}
    </div>
  )
}

function List({ tasks, now, onToggle, showAssignee }: { tasks: Task[]; now: Date; onToggle: (t: Task) => void; showAssignee: boolean }) {
  const today = new Date(now)
  today.setHours(0, 0, 0, 0)
  const day = 86400000
  const groups: [string, (t: Task) => boolean][] = [
    ['Po termíne', (t) => !t.done && new Date(t.due_at) < now],
    ['Dnes', (t) => new Date(t.due_at) >= now && new Date(t.due_at) < new Date(today.getTime() + day)],
    ['Zajtra', (t) => new Date(t.due_at) >= new Date(today.getTime() + day) && new Date(t.due_at) < new Date(today.getTime() + 2 * day)],
    ['Neskôr', (t) => new Date(t.due_at) >= new Date(today.getTime() + 2 * day)],
    ['Splnené', (t) => t.done && new Date(t.due_at) < now],
  ]
  if (!tasks.length) return <Empty>Žiadne úlohy.</Empty>
  return (
    <div>
      {groups.map(([label, test]) => {
        const rows = tasks.filter(test)
        if (!rows.length) return null
        return (
          <div key={label}>
            <h3 className={`border-y border-line bg-hover px-4 py-1.5 text-[13px] font-semibold ${label === 'Po termíne' ? 'text-alert' : 'text-muted'}`}>
              {label} <span className="num font-normal">{rows.length}</span>
            </h3>
            <ul className="divide-y divide-line">
              {rows.map((t) => (
                <li key={t.id} className="flex items-start gap-3 px-4 py-2">
                  <input type="checkbox" className="mt-1" checked={t.done} onChange={() => onToggle(t)} aria-label={`Splniť ${t.title}`} />
                  <div className="min-w-0 flex-1">
                    <div className={t.done ? 'text-muted line-through' : ''}>{t.title}</div>
                    <div className="truncate text-[13px] text-muted">
                      {TASK_KIND[t.kind]}
                      {t.company && (
                        <>
                          {', '}
                          <Link to={`/companies/${t.company.id}`}>{t.company.name}</Link>
                        </>
                      )}
                      {t.ticket_id && (
                        <>
                          {', '}
                          <Link to={`/tickets/${t.ticket_id}`}>tiket</Link>
                        </>
                      )}
                      {showAssignee && `, ${t.assignee?.name}`}
                      {t.priority !== 'normal' && `, priorita ${PRIORITY[t.priority].toLowerCase()}`}
                    </div>
                  </div>
                  <span className={`num shrink-0 text-[13px] ${t.overdue ? 'font-semibold text-alert' : 'text-muted'}`}>
                    {date(t.due_at)} {time(t.due_at)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )
      })}
    </div>
  )
}

function Week({ tasks, week, now, onSlot }: { tasks: Task[]; week: Date; now: Date; onSlot: (d: Date) => void }) {
  const hours = Array.from({ length: 11 }, (_, i) => 8 + i)
  const days = Array.from({ length: 7 }, (_, i) => new Date(week.getTime() + i * 86400000))
  const H = 44
  return (
    <div className="overflow-x-auto">
      <div className="grid min-w-[760px] grid-cols-[48px_repeat(7,minmax(0,1fr))]">
        <div />
        {days.map((d, i) => (
          <div key={i} className={`border-b border-l border-line px-2 py-1.5 text-[13px] ${d.toDateString() === now.toDateString() ? 'font-semibold' : 'text-muted'}`}>
            {DAYS[i]} {d.getDate()}. {d.getMonth() + 1}.
          </div>
        ))}
        <div>
          {hours.map((h) => (
            <div key={h} className="num pr-2 text-right text-[12px] text-muted" style={{ height: H }}>
              {h}:00
            </div>
          ))}
        </div>
        {days.map((d, i) => {
          const mine = tasks.filter((t) => new Date(t.due_at).toDateString() === d.toDateString())
          return (
            <div key={i} className={`relative border-l border-line ${i >= 5 ? 'bg-hover' : ''}`} style={{ height: H * hours.length }}>
              {hours.map((h) => (
                <button
                  key={h}
                  type="button"
                  aria-label={`Nová úloha ${DAYS[i]} ${h}:00`}
                  className="block w-full border-b border-[#efefec] hover:bg-hover"
                  style={{ height: H }}
                  onClick={() => {
                    const x = new Date(d)
                    x.setHours(h, 0)
                    onSlot(x)
                  }}
                />
              ))}
              {mine.map((t) => {
                const s = new Date(t.due_at)
                const top = (s.getHours() + s.getMinutes() / 60 - 8) * H
                const height = Math.max(22, (t.duration_min / 60) * H - 2)
                return (
                  <a
                    key={t.id}
                    href={t.ticket_id ? `#/tickets/${t.ticket_id}` : t.company ? `#/companies/${t.company.id}` : '#/tasks'}
                    className={`absolute left-0.5 right-0.5 overflow-hidden rounded border px-1.5 py-0.5 text-[12px] leading-tight ${t.done ? 'border-line bg-panel text-muted line-through' : t.overdue ? 'border-alert bg-panel' : t.kind === 'meeting' ? 'border-accent bg-[#eef3f9]' : 'border-line bg-panel'}`}
                    style={{ top: Math.max(0, top), height }}
                    title={`${t.title}, ${t.company?.name ?? ''}`}
                  >
                    <span className="num">{time(t.due_at)}</span> {t.title}
                  </a>
                )
              })}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function NewTask({ at, onClose }: { at: Date; onClose: () => void }) {
  const meta = useMeta()
  const { data: companies } = useData<{ items: { id: number; name: string }[] }>('/companies', { page_size: 500 })
  const [f, setF] = useState({ title: '', kind: 'call', due_at: localInput(at), duration_min: '30', priority: 'normal', assignee_id: String(meta.me.id), company_id: '' })
  const save = async () => {
    try {
      await api('/tasks', {
        method: 'POST',
        body: { ...f, duration_min: Number(f.duration_min), assignee_id: Number(f.assignee_id), company_id: f.company_id ? Number(f.company_id) : null },
      })
      toast('Úloha naplánovaná')
      onClose()
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title="Nová úloha" onClose={onClose}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Čo treba urobiť" className="sm:col-span-2">
          <Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        </Field>
        <Field label="Typ">
          <Select value={f.kind} onChange={(v) => setF({ ...f, kind: v })} options={Object.entries(TASK_KIND)} />
        </Field>
        <Field label="Priorita">
          <Select value={f.priority} onChange={(v) => setF({ ...f, priority: v })} options={Object.entries(PRIORITY).filter(([k]) => k !== 'urgent')} />
        </Field>
        <Field label="Termín">
          <Input type="datetime-local" value={f.due_at} onChange={(e) => setF({ ...f, due_at: e.target.value })} />
        </Field>
        <Field label="Trvanie">
          <Select
            value={f.duration_min}
            onChange={(v) => setF({ ...f, duration_min: v })}
            options={[
              ['15', '15 minút'],
              ['30', '30 minút'],
              ['60', '1 hodina'],
              ['120', '2 hodiny'],
            ]}
          />
        </Field>
        <Field label="Pre koho">
          <Select value={f.assignee_id} onChange={(v) => setF({ ...f, assignee_id: v })} options={meta.agents.map((a) => [a.id, a.name])} />
        </Field>
        <Field label="Firma">
          <Select value={f.company_id} onChange={(v) => setF({ ...f, company_id: v })} placeholder="Bez firmy" options={(companies?.items ?? []).map((c) => [c.id, c.name])} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Zrušiť</Button>
        <Button kind="primary" disabled={f.title.length < 2} onClick={save}>
          Uložiť
        </Button>
      </div>
    </Modal>
  )
}
