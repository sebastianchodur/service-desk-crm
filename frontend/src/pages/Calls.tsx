import { useEffect, useState, useSyncExternalStore } from 'react'
import { api, refreshAll, useData, type CompanyRef, type ContactRef, type Ref } from '../api'
import { ago, localInput, seconds } from '../format'
import { OUTCOME } from '../labels'
import { Button, Empty, Field, Input, Link, Loading, Modal, MultiPick, PageHeader, Pager, Select, Textarea, toast, useMeta, useNames } from '../ui'

// ---- dialer (opened from anywhere) ---------------------------------------------------------
type DialTarget = { phone?: string; contactId?: number; contactName?: string; ticketId?: number }
let target: DialTarget | null = null
const subs = new Set<() => void>()
export function openDialer(t: DialTarget) {
  target = t
  subs.forEach((s) => s())
}
function closeDialer() {
  target = null
  subs.forEach((s) => s())
}
export function DialerHost() {
  const t = useSyncExternalStore(
    (l) => {
      subs.add(l)
      return () => subs.delete(l)
    },
    () => target,
  )
  return t ? <Dialer t={t} /> : null
}

type Phase = 'idle' | 'ringing' | 'connected' | 'wrap'

function Dialer({ t }: { t: DialTarget }) {
  const meta = useMeta()
  const [phone, setPhone] = useState(t.phone ?? '')
  const [phase, setPhase] = useState<Phase>('idle')
  const [secs, setSecs] = useState(0)
  const [outcome, setOutcome] = useState('answered')
  const [notes, setNotes] = useState('')
  const [follow, setFollow] = useState(false)
  const [followTitle, setFollowTitle] = useState('Zavolať späť')
  const [followDue, setFollowDue] = useState(() => {
    const d = new Date(meta.now)
    d.setDate(d.getDate() + 1)
    d.setHours(10, 0)
    return localInput(d)
  })
  const [mkTicket, setMkTicket] = useState(false)
  const [subject, setSubject] = useState('')

  useEffect(() => {
    if (phase === 'ringing') {
      const id = setTimeout(() => setPhase('connected'), 2200)
      return () => clearTimeout(id)
    }
    if (phase === 'connected') {
      const id = setInterval(() => setSecs((s) => s + 1), 1000)
      return () => clearInterval(id)
    }
  }, [phase])

  const hangUp = (o: string) => {
    setOutcome(o)
    setPhase('wrap')
  }
  const save = async () => {
    try {
      await api('/calls', {
        method: 'POST',
        body: {
          phone,
          direction: 'out',
          contact_id: t.contactId ?? null,
          ticket_id: t.ticketId ?? null,
          duration_s: outcome === 'answered' ? Math.max(secs, 1) : 0,
          outcome,
          notes,
          follow_up_title: follow ? followTitle : null,
          follow_up_due: follow ? followDue : null,
          create_ticket: mkTicket && !t.ticketId,
          ticket_subject: subject || null,
        },
      })
      toast(`Hovor uložený${follow ? ', úloha naplánovaná' : ''}${mkTicket ? ', tiket vytvorený' : ''}`)
      closeDialer()
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }

  return (
    <Modal title={t.contactName ? `Hovor, ${t.contactName}` : 'Nový hovor'} onClose={phase === 'connected' ? () => hangUp('answered') : closeDialer}>
      {phase !== 'wrap' ? (
        <div className="flex flex-col items-center gap-4 py-2">
          <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+421 9xx xxx xxx" className="w-64 text-center text-lg" aria-label="Telefónne číslo" disabled={phase !== 'idle'} />
          <div className="num text-3xl">{phase === 'connected' ? seconds(secs) : phase === 'ringing' ? 'Vyzváňa…' : ' '}</div>
          {phase === 'idle' && (
            <div className="grid grid-cols-3 gap-2">
              {'123456789+0#'.split('').map((k) => (
                <button key={k} type="button" className="h-11 w-16 rounded border border-line text-lg hover:bg-hover" onClick={() => setPhone((p) => p + k)}>
                  {k}
                </button>
              ))}
            </div>
          )}
          <div className="flex gap-2">
            {phase === 'idle' && (
              <Button kind="primary" disabled={phone.replace(/\D/g, '').length < 9} onClick={() => setPhase('ringing')}>
                Volať
              </Button>
            )}
            {phase === 'ringing' && (
              <>
                <Button onClick={() => hangUp('no_answer')}>Nedvíha</Button>
                <Button onClick={() => hangUp('busy')}>Obsadené</Button>
                <Button onClick={() => hangUp('voicemail')}>Hlasová schránka</Button>
              </>
            )}
            {phase === 'connected' && (
              <Button kind="danger" onClick={() => hangUp('answered')}>
                Zavesiť
              </Button>
            )}
          </div>
          <p className="text-center text-[13px] text-muted">Simulované volanie. Spojenie sa nadviaže po 2 sekundách, nikam sa nevolá.</p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p>
            Hovor na <span className="num">{phone}</span>, dĺžka {seconds(outcome === 'answered' ? secs : 0)}
          </p>
          <Field label="Výsledok">
            <Select value={outcome} onChange={setOutcome} options={Object.entries(OUTCOME).filter(([k]) => k !== 'missed')} />
          </Field>
          <Field label="Poznámka k hovoru">
            <Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Čo sa dohodlo" />
          </Field>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />
            Naplánovať ďalší krok
          </label>
          {follow && (
            <div className="grid gap-2 sm:grid-cols-2">
              <Input value={followTitle} onChange={(e) => setFollowTitle(e.target.value)} aria-label="Názov úlohy" />
              <Input type="datetime-local" value={followDue} onChange={(e) => setFollowDue(e.target.value)} aria-label="Termín úlohy" />
            </div>
          )}
          {!t.ticketId && (
            <>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={mkTicket} onChange={(e) => setMkTicket(e.target.checked)} />
                Vytvoriť z hovoru tiket
              </label>
              {mkTicket && <Input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Predmet tiketu" aria-label="Predmet tiketu" />}
            </>
          )}
          <div className="flex justify-end gap-2">
            <Button onClick={closeDialer}>Zahodiť</Button>
            <Button kind="primary" onClick={save}>
              Uložiť hovor
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}

// ---- call log ----------------------------------------------------------------------------
type CallRow = {
  id: number
  direction: string
  phone: string
  company: CompanyRef | null
  contact: ContactRef | null
  agent: Ref | null
  department_id: number
  ticket_id: number | null
  started_at: string
  wait_s: number
  duration_s: number
  outcome: string
  notes: string
  recording: string | null
}
type CallRes = {
  items: CallRow[]
  total: number
  stats: { total: number; answered: number; missed: number; avg_duration_s: number; avg_wait_s: number; by_outcome: Record<string, number> }
}

export function Calls() {
  const meta = useMeta()
  const names = useNames()
  const isManager = meta.me.role === 'manager' || meta.me.role === 'admin'
  const [f, setF] = useState({ direction: '', outcome: [] as string[], department_id: '', agent_id: '', q: '', date_from: '', date_to: '' })
  const [page, setPage] = useState(1)
  const up = (p: Partial<typeof f>) => {
    setF({ ...f, ...p })
    setPage(1)
  }
  const { data } = useData<CallRes>('/calls', { ...f, page })
  const now = new Date(meta.now)
  const st = data?.stats
  return (
    <div>
      <PageHeader
        title="Hovory"
        sub="Záznam prichádzajúcich a odchádzajúcich hovorov z ústredne"
        actions={
          <Button kind="primary" onClick={() => openDialer({})}>
            Nový hovor
          </Button>
        }
      />
      {st && (
        <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
          {[
            ['Hovorov', st.total, ''],
            ['Prijatých', st.answered, ''],
            ['Zmeškaných', st.missed, st.missed > 0 ? 'text-alert' : ''],
            ['Priemerná dĺžka', seconds(st.avg_duration_s), ''],
            ['Priemerné čakanie', seconds(st.avg_wait_s), st.avg_wait_s > 90 ? 'text-warn' : ''],
          ].map(([l, v, c]) => (
            <div key={String(l)} className="rounded border border-line bg-panel px-4 py-3">
              <div className="text-[13px] text-muted">{l}</div>
              <div className={`num text-xl font-semibold ${c}`}>{v}</div>
            </div>
          ))}
        </div>
      )}
      <div className="rounded border border-line bg-panel">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <Input value={f.q} onChange={(e) => up({ q: e.target.value })} placeholder="Číslo alebo poznámka" className="w-full sm:w-56" aria-label="Hľadať hovor" />
          <Select ariaLabel="Smer" value={f.direction} onChange={(v) => up({ direction: v })} placeholder="Oba smery" options={[['in', 'Prichádzajúce'], ['out', 'Odchádzajúce']]} />
          <MultiPick label="Výsledok" values={f.outcome} onChange={(v) => up({ outcome: v })} options={Object.entries(OUTCOME)} />
          {isManager && <Select ariaLabel="Oddelenie" value={f.department_id} onChange={(v) => up({ department_id: v })} placeholder="Všetky oddelenia" options={meta.departments.map((d) => [d.id, d.name])} />}
          <Select
            ariaLabel="Agent"
            value={f.agent_id}
            onChange={(v) => up({ agent_id: v })}
            placeholder="Každý agent"
            options={[['me', 'Ja'], ...meta.agents.filter((a) => isManager || a.department_id === meta.me.department_id).map((a) => [String(a.id), a.name] as [string, string])]}
          />
          <label className="flex items-center gap-1.5 text-muted">
            Od <Input type="date" value={f.date_from} onChange={(e) => up({ date_from: e.target.value })} />
          </label>
          <label className="flex items-center gap-1.5 text-muted">
            do <Input type="date" value={f.date_to} onChange={(e) => up({ date_to: e.target.value })} />
          </label>
        </div>
        {!data ? (
          <Loading />
        ) : data.items.length === 0 ? (
          <Empty>Žiadne hovory.</Empty>
        ) : (
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Kedy</th>
                <th className="px-2 py-2 font-normal">Volajúci</th>
                <th className="hidden px-2 py-2 font-normal md:table-cell">Agent</th>
                <th className="px-2 py-2 font-normal">Výsledok</th>
                <th className="hidden px-2 py-2 text-right font-normal sm:table-cell">Dĺžka</th>
                <th className="hidden px-4 py-2 font-normal lg:table-cell">Poznámka</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} className="border-b border-line last:border-0">
                  <td className="whitespace-nowrap px-4 py-2.5">
                    {ago(c.started_at, now)}
                    <div className="text-[13px] text-muted">{c.direction === 'in' ? 'prichádzajúci' : 'odchádzajúci'}</div>
                  </td>
                  <td className="max-w-[240px] px-2 py-2.5">
                    <div className="truncate">{c.contact ? <Link to={`/contacts/${c.contact.id}`}>{c.contact.name}</Link> : <span className="num">{c.phone}</span>}</div>
                    <div className="truncate text-[13px] text-muted">{c.company?.name}</div>
                  </td>
                  <td className="hidden px-2 py-2.5 md:table-cell">
                    {c.agent?.name ?? <span className="text-muted">nikto</span>}
                    <div className="text-[13px] text-muted">{names.dept(c.department_id)}</div>
                  </td>
                  <td className={`px-2 py-2.5 ${c.outcome === 'missed' ? 'font-semibold text-alert' : ''}`}>
                    {OUTCOME[c.outcome]}
                    {c.ticket_id && (
                      <div className="text-[13px]">
                        <Link to={`/tickets/${c.ticket_id}`} className="text-muted">
                          tiket
                        </Link>
                      </div>
                    )}
                  </td>
                  <td className="num hidden px-2 py-2.5 text-right sm:table-cell">{seconds(c.duration_s)}</td>
                  <td className="hidden max-w-[320px] truncate px-4 py-2.5 text-muted lg:table-cell">{c.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data && data.total > 0 && <Pager page={page} total={data.total} size={30} onPage={setPage} />}
      </div>
    </div>
  )
}
