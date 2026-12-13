import { useState } from 'react'
import { api, currentAgentId, refreshAll, useData } from '../api'
import { date, dateTime, money } from '../format'
import { Button, Empty, Field, Input, Link, Loading, Modal, PageHeader, Panel, Select, Tabs, Textarea, go, toast } from '../ui'

type Overview = {
  finance: boolean
  to_approve: number
  my_pending: number
  rules: string[]
  limits: { finance: number; board: number }
  stuck?: number
  pending?: number
  payable?: number
  payable_sum?: number
  payments_todo?: number
  receivable_sum?: number
  overdue?: number
  overdue_sum?: number
}
type Step = { label: string; approver: string; decision: 'approved' | 'rejected' | null; at: string | null; comment: string; current: boolean }
type Approval = {
  id: number
  number: string
  kind: string
  kind_text: string
  title: string
  supplier: string
  supplier_vs: string
  company: { id: number; name: string } | null
  amount: number
  department: string
  requested_by: string
  mine: boolean
  created_at: string
  due_at: string | null
  due_in_days: number | null
  status: string
  status_text: string
  waiting_on: string | null
  waiting_label: string | null
  waiting_days: number
  stuck: boolean
  due_soon: boolean
  can_decide: boolean
  can_remind: boolean
  reject_reason: string | null
  paid_at: string | null
  progress: string
  description?: string
  steps?: Step[]
}
type InvoiceRef = { order_id: number; number: string; company: { id: number; name: string } | null; total: number; paid: boolean }
type Payment = {
  id: number
  booked_at: string
  amount: number
  currency: string
  vs: string
  iban: string
  name: string
  message: string
  status: string
  status_text: string
  rule_text: string
  note: string
  invoice: InvoiceRef | null
  suggested: InvoiceRef | null
  approval: { id: number; number: string; title: string } | null
  resolved_by: string | null
  todo: boolean
}
type Statement = { id: number; filename: string; imported_at: string; lines: number; new: number; duplicates: number; by: string | null }
type Bank = { items: Payment[]; statements: Statement[]; open_invoices: { order_id: number; vs: string; company: string; remaining: number }[] }
type Receivable = {
  order_id: number
  number: string
  vs: string
  company: { id: number; name: string }
  total: number
  remaining: number
  partly_paid: boolean
  due_at: string
  days_overdue: number
  overdue: boolean
  paid_at: string | null
  reminder_level: number
  reminded_at: string | null
  can_remind: boolean
}

type Tab = 'todo' | 'requests' | 'payable' | 'bank' | 'receivables'

export function Finance({ route }: { route: string[] }) {
  const { data: ov } = useData<Overview>('/finance/overview')
  const [creating, setCreating] = useState(false)
  if (!ov) return <Loading />
  const tab = (route[1] as Tab) || 'todo'
  const openId = route[1] === 'approval' && route[2] ? Number(route[2]) : null
  const tabs: [Tab, string][] = [
    ['todo', ov.to_approve ? `Na schválenie (${ov.to_approve})` : 'Na schválenie'],
    ['requests', 'Žiadosti'],
  ]
  if (ov.finance) {
    tabs.push(['payable', 'Na úhradu'], ['bank', ov.payments_todo ? `Platby z banky (${ov.payments_todo})` : 'Platby z banky'], ['receivables', 'Pohľadávky'])
  }
  const current: Tab = openId ? 'todo' : tab
  return (
    <>
      <PageHeader
        title="Financie"
        sub="Schvaľovanie faktúr dodávateľov, výdavkov a dobropisov. Platby z výpisu banky spárované s vydanými faktúrami a upomienky."
        actions={
          <Button kind="primary" onClick={() => setCreating(true)}>
            Nová žiadosť
          </Button>
        }
      />
      {ov.finance && <Numbers ov={ov} />}
      <Tabs value={current} onChange={(t) => go(`/finance/${t}`)} tabs={tabs} />
      <div className="mt-4">
        {current === 'todo' && <Todo ov={ov} />}
        {current === 'requests' && <Requests finance={ov.finance} />}
        {current === 'payable' && <Payable />}
        {current === 'bank' && <BankTab />}
        {current === 'receivables' && <Receivables />}
      </div>
      {openId && <ApprovalModal id={openId} onClose={() => history.back()} />}
      {creating && <NewRequest onClose={() => setCreating(false)} />}
    </>
  )
}

function Numbers({ ov }: { ov: Overview }) {
  const cells: [string, string, string, string][] = [
    ['Čaká na vás', String(ov.to_approve), ov.to_approve ? 'font-semibold' : '', '/finance/todo'],
    ['Zaseknuté žiadosti', `${ov.stuck ?? 0} z ${ov.pending ?? 0}`, ov.stuck ? 'text-warn font-semibold' : '', '/finance/requests'],
    ['Na úhradu dodávateľom', money(ov.payable_sum ?? 0), '', '/finance/payable'],
    ['Platby na vyriešenie', String(ov.payments_todo ?? 0), ov.payments_todo ? 'font-semibold' : '', '/finance/bank'],
    ['Po splatnosti u zákazníkov', money(ov.overdue_sum ?? 0), ov.overdue ? 'text-alert font-semibold' : '', '/finance/receivables'],
  ]
  return (
    <div className="mb-4 grid grid-cols-2 overflow-hidden rounded border border-line bg-panel sm:grid-cols-3 lg:grid-cols-5">
      {cells.map(([label, value, cls, to], i) => (
        <a key={label} href={`#${to}`} className={`-mb-px -mr-px border-b border-r border-line px-4 py-3 hover:bg-hover ${i === cells.length - 1 ? 'col-span-2 sm:col-span-1' : ''}`}>
          <div className="text-[13px] text-muted">{label}</div>
          <div className={`num mt-0.5 text-lg ${cls}`}>{value}</div>
        </a>
      ))}
    </div>
  )
}

// ---- approvals ------------------------------------------------------------------------------
function Todo({ ov }: { ov: Overview }) {
  const { data } = useData<Approval[]>('/finance/approvals', { scope: 'todo' })
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[1fr_320px]">
      <Panel title="Čaká na vaše rozhodnutie" pad={false} className="min-w-0">
        {!data ? <Loading /> : data.length === 0 ? <Empty>Nič nečaká na vaše schválenie.</Empty> : <ApprovalList items={data} forMe />}
      </Panel>
      <Panel title="Pravidlá schvaľovania">
        <ol className="list-decimal space-y-1.5 pl-4 leading-snug">
          {ov.rules.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ol>
      </Panel>
    </div>
  )
}

function Requests({ finance }: { finance: boolean }) {
  const [scope, setScope] = useState(finance ? 'all' : 'mine')
  const [status, setStatus] = useState('')
  const { data } = useData<Approval[]>('/finance/approvals', { scope, status })
  return (
    <Panel
      title="Žiadosti"
      pad={false}
      actions={
        <>
          <Select
            ariaLabel="Čie žiadosti"
            value={scope}
            onChange={setScope}
            options={[
              ['all', 'Všetky, ktoré vidím'],
              ['mine', 'Moje žiadosti'],
            ]}
          />
          <Select
            ariaLabel="Stav"
            value={status}
            onChange={setStatus}
            options={[
              ['', 'Každý stav'],
              ['pending', 'Čakajúce'],
              ['approved', 'Schválené'],
              ['paid', 'Uhradené'],
              ['rejected', 'Zamietnuté'],
            ]}
          />
        </>
      }
    >
      {!data ? <Loading /> : data.length === 0 ? <Empty>Žiadne žiadosti.</Empty> : <ApprovalList items={data} showStatus />}
    </Panel>
  )
}

function ApprovalList({ items, showStatus, forMe }: { items: Approval[]; showStatus?: boolean; forMe?: boolean }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((a) => (
        <li key={a.id}>
          <a href={`#/finance/approval/${a.id}`} className="grid gap-x-4 gap-y-1 px-4 py-3 hover:bg-hover sm:grid-cols-[1fr_auto]">
            <div className="min-w-0">
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="font-semibold">{a.title}</span>
                <span className="text-[13px] text-muted">
                  {a.number}, {a.kind_text.toLowerCase()}
                </span>
              </div>
              <div className="text-[13px] text-muted">
                {a.kind === 'credit_note' ? `pre ${a.company?.name ?? ''}` : a.supplier} · podal(a) {a.requested_by}, {a.department}
              </div>
              <Flags a={a} showStatus={showStatus} forMe={forMe} />
            </div>
            <div className="num whitespace-nowrap font-semibold sm:text-right">{money(a.amount, 2)}</div>
          </a>
        </li>
      ))}
    </ul>
  )
}

function Flags({ a, showStatus, forMe }: { a: Approval; showStatus?: boolean; forMe?: boolean }) {
  const bits: [string, string][] = []
  if (showStatus) bits.push([a.status === 'rejected' ? 'text-alert' : a.status === 'pending' ? '' : 'text-ok', a.status_text])
  const [done, all] = a.progress.split('/').map(Number)
  const days = `${a.waiting_days} ${a.waiting_days === 1 ? 'deň' : a.waiting_days < 5 ? 'dni' : 'dní'}`
  if (a.status === 'pending' && a.waiting_on) bits.push(['', forMe ? `krok ${done + 1} z ${all}` : `čaká na: ${a.waiting_on} (${a.waiting_label?.toLowerCase()}), krok ${done + 1} z ${all}`])
  if (a.stuck) bits.push(['text-warn font-semibold', forMe ? `čaká na vás ${days}` : `zaseknutá ${days}`])
  if (a.status === 'pending' && a.due_in_days !== null && a.due_soon)
    bits.push([
      'text-alert font-semibold',
      a.due_in_days < 0 ? `faktúra je ${-a.due_in_days} dní po splatnosti` : a.due_in_days === 0 ? 'splatná dnes' : `splatná o ${a.due_in_days} ${a.due_in_days < 5 ? 'dni' : 'dní'}`,
    ])
  if (!bits.length) return null
  return (
    <div className="mt-1 flex flex-wrap gap-x-3 text-[13px]">
      {bits.map(([cls, t]) => (
        <span key={t} className={cls}>
          {t}
        </span>
      ))}
    </div>
  )
}

function ApprovalModal({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: a } = useData<Approval>(`/finance/approvals/${id}`)
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const act = async (path: string, body?: unknown, done?: string) => {
    setBusy(true)
    try {
      const r = await api<{ message?: string }>(`/finance/approvals/${id}/${path}`, { method: 'POST', body })
      toast(r.message ?? done ?? 'Uložené.')
      setComment('')
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  return (
    <Modal title={a ? `${a.number}: ${a.title}` : 'Žiadosť'} onClose={onClose} wide>
      {!a ? (
        <Loading />
      ) : (
        <div className="space-y-4">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-muted">Druh</dt>
            <dd>{a.kind_text}</dd>
            <dt className="text-muted">{a.kind === 'credit_note' ? 'Zákazník' : a.kind === 'expense' ? 'Komu' : 'Dodávateľ'}</dt>
            <dd>{a.company ? <Link to={`/companies/${a.company.id}`}>{a.company.name}</Link> : a.supplier}</dd>
            <dt className="text-muted">Suma</dt>
            <dd className="num font-semibold">{money(a.amount, 2)}</dd>
            {a.supplier_vs && (
              <>
                <dt className="text-muted">Variabilný symbol</dt>
                <dd className="num">{a.supplier_vs}</dd>
              </>
            )}
            {a.due_at && (
              <>
                <dt className="text-muted">Splatnosť</dt>
                <dd className={a.due_soon ? 'font-semibold text-alert' : ''}>{date(a.due_at)}</dd>
              </>
            )}
            <dt className="text-muted">Podal(a)</dt>
            <dd>
              {a.requested_by}, {a.department}, {dateTime(a.created_at)}
            </dd>
            <dt className="text-muted">Stav</dt>
            <dd className={a.status === 'rejected' ? 'text-alert' : ''}>
              {a.status_text}
              {a.paid_at ? `, ${date(a.paid_at)}` : ''}
            </dd>
          </dl>
          {a.description && <p className="whitespace-pre-line">{a.description}</p>}
          <div>
            <h3 className="mb-2 font-semibold">Postup schvaľovania</h3>
            <ol className="space-y-2">
              {a.steps?.map((st, i) => (
                <li key={i} className={`rounded border px-3 py-2 ${st.current ? 'border-ink' : 'border-line'}`}>
                  <div className="flex flex-wrap justify-between gap-x-3">
                    <span>
                      {i + 1}. {st.label}: <b>{st.approver}</b>
                    </span>
                    <span className={st.decision === 'rejected' ? 'text-alert' : st.decision === 'approved' ? 'text-ok' : 'text-muted'}>
                      {st.decision === 'approved'
                        ? `schválil(a) ${dateTime(st.at)}`
                        : st.decision === 'rejected'
                          ? `zamietol(a) ${dateTime(st.at)}`
                          : st.current
                            ? a.waiting_days === 0
                              ? 'čaká od dnes'
                              : `čaká ${a.waiting_days} ${a.waiting_days === 1 ? 'deň' : a.waiting_days < 5 ? 'dni' : 'dní'}`
                            : 'ďalej v poradí'}
                    </span>
                  </div>
                  {st.comment && <p className="mt-1 text-[13px]">„{st.comment}“</p>}
                </li>
              ))}
            </ol>
          </div>
          {a.can_decide && (
            <div className="space-y-2 border-t border-line pt-4">
              <Field label="Poznámka (pri zamietnutí povinná, žiadateľ ju uvidí)">
                <Textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} />
              </Field>
              <div className="flex flex-wrap gap-2">
                <Button kind="primary" disabled={busy} onClick={() => act('decide', { decision: 'approved', comment }, 'Schválené.')}>
                  Schváliť
                </Button>
                <Button kind="danger" disabled={busy} onClick={() => act('decide', { decision: 'rejected', comment }, 'Zamietnuté.')}>
                  Zamietnuť
                </Button>
              </div>
            </div>
          )}
          {a.can_remind && !a.can_decide && (
            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
              <Button disabled={busy} onClick={() => act('remind')}>
                Pripomenúť schvaľovateľovi
              </Button>
              <span className="text-[13px] text-muted">{a.waiting_on} dostane úlohu v Úlohách a kalendári.</span>
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}

function NewRequest({ onClose }: { onClose: () => void }) {
  const { data: companies } = useData<{ items: { id: number; name: string }[] }>('/companies', { page_size: 500 })
  const [f, setF] = useState({ kind: 'supplier_invoice', title: '', supplier: '', supplier_vs: '', company_id: '', amount: '', due_date: '', description: '' })
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v })
  const save = async () => {
    setBusy(true)
    try {
      const r = await api<{ id: number; message: string }>('/finance/approvals', {
        method: 'POST',
        body: { ...f, amount: Number(f.amount.replace(',', '.')), company_id: f.company_id ? Number(f.company_id) : null, due_date: f.due_date || null },
      })
      toast(r.message)
      refreshAll()
      onClose()
      go('/finance/requests')
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  return (
    <Modal title="Nová žiadosť o schválenie" onClose={onClose}>
      <div className="grid gap-3">
        <Field label="Druh">
          <Select
            value={f.kind}
            onChange={set('kind')}
            options={[
              ['supplier_invoice', 'Faktúra dodávateľa'],
              ['expense', 'Výdavok (preplatenie zamestnancovi)'],
              ['credit_note', 'Dobropis zákazníkovi'],
            ]}
          />
        </Field>
        <Field label="Čo to je">
          <Input value={f.title} onChange={(e) => set('title')(e.target.value)} placeholder="Napríklad: Náhradné diely pre kávovary, december" />
        </Field>
        {f.kind === 'supplier_invoice' && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Dodávateľ">
              <Input value={f.supplier} onChange={(e) => set('supplier')(e.target.value)} />
            </Field>
            <Field label="Variabilný symbol">
              <Input value={f.supplier_vs} inputMode="numeric" onChange={(e) => set('supplier_vs')(e.target.value)} />
            </Field>
          </div>
        )}
        {f.kind === 'credit_note' && (
          <Field label="Zákazník">
            <Select value={f.company_id} onChange={set('company_id')} placeholder="Vyberte firmu" options={(companies?.items ?? []).map((c) => [c.id, c.name])} />
          </Field>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Suma s DPH (€)">
            <Input value={f.amount} inputMode="decimal" onChange={(e) => set('amount')(e.target.value)} />
          </Field>
          {f.kind === 'supplier_invoice' && (
            <Field label="Splatnosť">
              <Input type="date" value={f.due_date} onChange={(e) => set('due_date')(e.target.value)} />
            </Field>
          )}
        </div>
        <Field label="Poznámka pre schvaľovateľa">
          <Textarea rows={3} value={f.description} onChange={(e) => set('description')(e.target.value)} />
        </Field>
        <p className="text-[13px] text-muted">Kto bude schvaľovať, určí suma a vaše oddelenie podľa pravidiel na karte Na schválenie.</p>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Zrušiť</Button>
          <Button kind="primary" disabled={busy || !f.title.trim() || !f.amount} onClick={save}>
            Odoslať na schválenie
          </Button>
        </div>
      </div>
    </Modal>
  )
}

// ---- paying suppliers -----------------------------------------------------------------------
function Payable() {
  const { data: open } = useData<Approval[]>('/finance/approvals', { scope: 'all', status: 'approved' })
  const { data: paid } = useData<Approval[]>('/finance/approvals', { scope: 'all', status: 'paid' })
  const download = async () => {
    const res = await fetch('/api/finance/payables/export.csv', { headers: { 'X-Agent-Id': currentAgentId() ?? '' } })
    if (!res.ok) return toast('Príkaz sa nepodarilo pripraviť.', true)
    const url = URL.createObjectURL(await res.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = 'prikaz-na-uhradu.csv'
    link.click()
    URL.revokeObjectURL(url)
  }
  const total = (open ?? []).reduce((s, a) => s + a.amount, 0)
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <Panel
        title={`Schválené, čaká na úhradu: ${money(total, 2)}`}
        pad={false}
        className="min-w-0"
        actions={
          <Button small disabled={!open?.length} onClick={download}>
            Príkaz na úhradu (CSV)
          </Button>
        }
      >
        {!open ? <Loading /> : open.length === 0 ? <Empty>Nič nečaká na úhradu.</Empty> : <PayRows items={open} />}
        <p className="border-t border-line px-4 py-2.5 text-[13px] text-muted">
          Súbor sa nahrá do internet bankingu. Keď platba príde na výpise, CRM ju podľa variabilného symbolu označí ako uhradenú.
        </p>
      </Panel>
      <Panel title="Naposledy uhradené" pad={false} className="min-w-0">
        {!paid ? <Loading /> : paid.length === 0 ? <Empty>Zatiaľ nič.</Empty> : <PayRows items={paid.slice(0, 12)} />}
      </Panel>
    </div>
  )
}

function PayRows({ items }: { items: Approval[] }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((a) => (
        <li key={a.id}>
          <a href={`#/finance/approval/${a.id}`} className="flex items-start justify-between gap-3 px-4 py-2.5 hover:bg-hover">
            <div className="min-w-0">
              <div className="font-semibold">{a.kind === 'credit_note' ? a.company?.name : a.supplier}</div>
              <div className="text-[13px] text-muted">
                {a.title}
                {a.supplier_vs ? `, VS ${a.supplier_vs}` : ''}
              </div>
            </div>
            <div className="shrink-0 text-right">
              <div className="num whitespace-nowrap font-semibold">{money(a.amount, 2)}</div>
              <div className="text-[13px] text-muted">{a.paid_at ? `uhradené ${date(a.paid_at)}` : a.due_at ? `splatné ${date(a.due_at)}` : ''}</div>
            </div>
          </a>
        </li>
      ))}
    </ul>
  )
}

// ---- bank statement -------------------------------------------------------------------------
type ImportResult = { new: number; duplicates: number; counts: Record<string, number>; problems: string[] }
const COUNT_SK: [string, string][] = [
  ['matched', 'spárované'],
  ['partial', 'čiastočná úhrada'],
  ['overpaid', 'preplatok'],
  ['outgoing', 'úhrady dodávateľom'],
  ['suggested', 'na potvrdenie'],
  ['unmatched', 'nespárované'],
  ['ignored', 'poplatky banky'],
]

function BankTab() {
  const [show, setShow] = useState('todo')
  const { data } = useData<Bank>('/finance/bank/payments', { show })
  const [result, setResult] = useState<ImportResult | null>(null)
  const [busy, setBusy] = useState(false)
  const load = async (filename: string, content: string) => {
    setBusy(true)
    try {
      const r = await api<ImportResult>('/finance/bank/import', { method: 'POST', body: { filename, content } })
      setResult(r)
      setShow(r.new ? 'all' : show)
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  const demo = async () => {
    const st = await api<{ filename: string; content: string }>('/finance/bank/demo-statement')
    await load(st.filename, st.content)
  }
  const file = async (f: File | undefined) => {
    if (f) await load(f.name, await f.text())
  }
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[1fr_300px]">
      <Panel
        title="Platby"
        pad={false}
        className="min-w-0"
        actions={
          <Select
            ariaLabel="Ktoré platby"
            value={show}
            onChange={setShow}
            options={[
              ['todo', 'Na vyriešenie'],
              ['in', 'Prijaté'],
              ['out', 'Odoslané'],
              ['all', 'Všetky'],
            ]}
          />
        }
      >
        {!data ? (
          <Loading />
        ) : data.items.length === 0 ? (
          <Empty>{show === 'todo' ? 'Všetky platby sú spárované. Nový výpis nahrajte vpravo.' : 'Žiadne platby.'}</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {data.items.map((p) => (
              <PaymentRow key={p.id} p={p} open={data.open_invoices} />
            ))}
          </ul>
        )}
      </Panel>
      <div className="min-w-0 space-y-4">
        <Panel title="Výpis z banky">
          <p className="mb-3 text-[13px] leading-snug text-muted">CSV z internet bankingu so stĺpcami Dátum, Suma, VS, Protiúčet, Názov protistrany a Správa. Ten istý riadok sa nezapíše dvakrát.</p>
          <label className={`mb-2 flex cursor-pointer items-center justify-center rounded border border-dashed border-line px-3 py-3 hover:bg-hover ${busy ? 'opacity-40' : ''}`}>
            <input type="file" accept=".csv,text/csv" className="sr-only" disabled={busy} onChange={(e) => file(e.target.files?.[0])} />
            Nahrať súbor CSV
          </label>
          <Button className="w-full" disabled={busy} onClick={demo}>
            Načítať ukážkový výpis
          </Button>
          {result && (
            <div className="mt-3 border-t border-line pt-3 text-[13px]">
              <p className="font-semibold">
                {result.new} nových platieb{result.duplicates ? `, ${result.duplicates} už bolo načítaných` : ''}
              </p>
              <p className="text-muted">
                {COUNT_SK.filter(([k]) => result.counts[k])
                  .map(([k, l]) => `${l}: ${result.counts[k]}`)
                  .join(', ')}
              </p>
              {result.problems.map((x) => (
                <p key={x} className="text-alert">
                  {x}
                </p>
              ))}
            </div>
          )}
        </Panel>
        <Panel title="Posledné výpisy" pad={false}>
          <ul className="divide-y divide-line text-[13px]">
            {data?.statements.map((st) => (
              <li key={st.id} className="px-4 py-2">
                <div>{st.filename}</div>
                <div className="text-muted">
                  {dateTime(st.imported_at)}, {st.new} nových{st.duplicates ? `, ${st.duplicates} duplicitných` : ''}
                  {st.by ? `, ${st.by}` : ''}
                </div>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  )
}

const PAY_CLASS: Record<string, string> = { unmatched: 'text-alert font-semibold', suggested: 'text-warn font-semibold', partial: 'text-warn', overpaid: 'text-warn' }

function PaymentRow({ p, open }: { p: Payment; open: Bank['open_invoices'] }) {
  const [pick, setPick] = useState(p.suggested ? String(p.suggested.order_id) : '')
  const [note, setNote] = useState('')
  const [parking, setParking] = useState(false)
  const [busy, setBusy] = useState(false)
  const post = async (path: string, body: unknown) => {
    setBusy(true)
    try {
      const r = await api<{ message?: string }>(`/finance/bank/payments/${p.id}/${path}`, { method: 'POST', body })
      toast(r.message ?? 'Uložené.')
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  const target = p.invoice ?? p.suggested
  return (
    <li className="px-4 py-3">
      <div className="grid gap-x-4 gap-y-1 sm:grid-cols-[1fr_auto]">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <span className="font-semibold">{p.name || 'Bez názvu'}</span>
            <span className="text-[13px] text-muted">{date(p.booked_at)}</span>
          </div>
          <div className="text-[13px] text-muted [overflow-wrap:anywhere]">
            {p.vs ? `VS ${p.vs}` : 'bez VS'}
            {p.message ? ` · „${p.message}“` : ''}
            {p.iban ? ` · ${p.iban}` : ''}
          </div>
          <div className="mt-1 text-[13px]">
            <span className={PAY_CLASS[p.status] ?? 'text-ok'}>{p.status_text}</span>
            {target && p.status !== 'suggested' && (
              <>
                {' '}
                s faktúrou <Link to={`/companies/${target.company?.id}`}>{target.number}</Link>
              </>
            )}
            {p.approval && (
              <>
                {' '}
                pre <Link to={`/finance/approval/${p.approval.id}`}>{p.approval.number}</Link>
              </>
            )}
            {p.rule_text && <span className="text-muted">, {p.rule_text}</span>}
            {p.note && <span className="text-muted">. {p.note}</span>}
          </div>
        </div>
        <div className={`num whitespace-nowrap font-semibold sm:text-right ${p.amount < 0 ? '' : 'text-ok'}`}>
          {p.amount > 0 ? '+' : ''}
          {money(p.amount, 2)}
        </div>
      </div>
      {p.todo && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {p.amount > 0 && (
            <>
              <Select
                ariaLabel="Faktúra"
                className="max-w-full sm:max-w-[340px]"
                value={pick}
                onChange={setPick}
                placeholder="Vyberte faktúru"
                options={open.map((i) => [i.order_id, `FA-${i.vs}, ${i.company}, ${money(i.remaining, 2)}`])}
              />
              <Button small kind="primary" disabled={busy || !pick} onClick={() => post('confirm', { order_id: Number(pick) })}>
                {p.suggested && pick === String(p.suggested.order_id) ? `Potvrdiť ${p.suggested.number}` : 'Spárovať'}
              </Button>
            </>
          )}
          {!parking ? (
            <Button small kind="ghost" onClick={() => setParking(true)}>
              Nie je to úhrada faktúry
            </Button>
          ) : (
            <>
              <Input className="min-w-0 flex-1" placeholder="Čo to je (napr. záloha, vrátenie, omyl)" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button small disabled={busy || note.trim().length < 5} onClick={() => post('ignore', { note })}>
                Uložiť
              </Button>
            </>
          )}
        </div>
      )}
    </li>
  )
}

// ---- receivables ----------------------------------------------------------------------------
function Receivables() {
  const [show, setShow] = useState('unpaid')
  const { data } = useData<{ items: Receivable[]; sum: number }>('/finance/receivables', { show })
  const [busy, setBusy] = useState<number | null>(null)
  const remind = async (r: Receivable) => {
    setBusy(r.order_id)
    try {
      const out = await api<{ message: string }>(`/finance/receivables/${r.order_id}/reminder`, { method: 'POST' })
      toast(out.message)
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(null)
  }
  return (
    <Panel
      title={data ? (show === 'paid' ? 'Uhradené faktúry' : `Zostáva uhradiť: ${money(data.sum, 2)}`) : 'Pohľadávky'}
      pad={false}
      actions={
        <Select
          ariaLabel="Ktoré faktúry"
          value={show}
          onChange={setShow}
          options={[
            ['unpaid', 'Neuhradené'],
            ['overdue', 'Po splatnosti'],
            ['paid', 'Uhradené'],
          ]}
        />
      }
    >
      {!data ? (
        <Loading />
      ) : data.items.length === 0 ? (
        <Empty>Žiadne faktúry.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {data.items.map((r) => (
            <li key={r.order_id} className="grid items-center gap-x-4 gap-y-1 px-4 py-2.5 sm:grid-cols-[1fr_150px_120px_260px]">
              <div className="min-w-0">
                <Link to={`/companies/${r.company.id}`} className="font-semibold">
                  {r.company.name}
                </Link>
                <div className="text-[13px] text-muted">
                  {r.number}, VS {r.vs}
                  {r.partly_paid ? `, uhradené ${money(r.total - r.remaining, 2)} z ${money(r.total, 2)}` : ''}
                </div>
              </div>
              <div className={`text-[13px] ${r.overdue && !r.paid_at ? 'font-semibold text-alert' : 'text-muted'}`}>
                {r.paid_at
                  ? `uhradené ${date(r.paid_at)}`
                  : r.overdue
                    ? `${r.days_overdue} ${r.days_overdue === 1 ? 'deň' : r.days_overdue < 5 ? 'dni' : 'dní'} po splatnosti`
                    : `splatná ${date(r.due_at)}`}
              </div>
              <div className="num whitespace-nowrap font-semibold sm:text-right">{money(r.paid_at ? r.total : r.remaining, 2)}</div>
              <div className="flex items-center gap-2 sm:justify-end">
                {r.reminder_level > 0 && (
                  <span className="text-[13px] text-muted">
                    {r.reminder_level}. upomienka {r.reminded_at ? date(r.reminded_at) : ''}
                  </span>
                )}
                {r.can_remind && (
                  <Button small disabled={busy === r.order_id} onClick={() => remind(r)}>
                    Poslať {r.reminder_level + 1}. upomienku
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
