import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import { api, refreshAll, useData, type CompanyRef, type ContactRef, type Ref, type Template } from '../api'
import { ago, dateTime, money } from '../format'
import { SMS_STATUS } from '../labels'
import { smsInfo, stripDiacritics } from '../smsinfo'
import { Button, Empty, Field, Input, Link, Loading, Modal, MultiPick, PageHeader, Pager, Panel, Select, Textarea, toast, useMeta } from '../ui'

type SmsRow = {
  id: number
  direction: string
  phone: string
  body: string
  encoding: string
  segments: number
  cost_eur: number
  status: string
  error: string | null
  provider_ref: string
  company: CompanyRef | null
  contact: ContactRef | null
  agent: Ref | null
  ticket_id: number | null
  campaign: string | null
  created_at: string
  delivered_at: string | null
}
type Stats = { sent: number; received: number; by_status: Record<string, number>; delivery_rate: number | null; segments: number; cost_eur: number; today: number; campaigns: string[] }
type ContactOpt = { id: number; name: string; phone: string; sms_opt_in: boolean; company: CompanyRef | null }

// ---- quick SMS modal -----------------------------------------------------------------------
type Target = { contactId: number; name: string; ticketId?: number }
let target: Target | null = null
const subs = new Set<() => void>()
export function openSms(t: Target) {
  target = t
  subs.forEach((s) => s())
}
function close() {
  target = null
  subs.forEach((s) => s())
}
export function SmsHost() {
  const t = useSyncExternalStore(
    (l) => {
      subs.add(l)
      return () => subs.delete(l)
    },
    () => target,
  )
  return t ? (
    <Modal title={`SMS pre ${t.name}`} onClose={close}>
      <Composer contactIds={[t.contactId]} ticketId={t.ticketId} onSent={close} compact />
    </Modal>
  ) : null
}

function Composer({ contactIds: initial = [], ticketId, onSent, compact }: { contactIds?: number[]; ticketId?: number; onSent?: () => void; compact?: boolean }) {
  const [contactIds, setContactIds] = useState<number[]>(initial)
  const [phones, setPhones] = useState('')
  const [body, setBody] = useState('')
  const [tpl, setTpl] = useState('')
  const [campaign, setCampaign] = useState('')
  const [find, setFind] = useState('')
  const [busy, setBusy] = useState(false)
  const { data: templates } = useData<Template[]>('/templates', { channel: 'sms' })
  const { data: found } = useData<{ items: ContactOpt[] }>(find.length >= 2 ? '/contacts' : null, { q: find, page_size: 8 })
  const { data: picked } = useData<{ items: ContactOpt[] }>(!compact && contactIds.length ? '/contacts' : null, { page_size: 500 })
  const info = smsInfo(body)
  const phoneList = phones.split(/[,;\n]/).map((p) => p.trim()).filter(Boolean)
  const recipients = contactIds.length + phoneList.length
  const pickedRows = (picked?.items ?? []).filter((c) => contactIds.includes(c.id))

  const send = async () => {
    setBusy(true)
    try {
      const r = await api<{ items: SmsRow[]; cost_eur: number }>('/sms', {
        method: 'POST',
        body: { body, contact_ids: contactIds, phones: phoneList, ticket_id: ticketId ?? null, template_id: tpl ? Number(tpl) : null, campaign: campaign || null },
      })
      const failed = r.items.filter((m) => m.status === 'failed')
      toast(
        failed.length
          ? `Odoslané ${r.items.length - failed.length}, nedoručiteľné ${failed.length} (${failed[0].error})`
          : `${r.items.length} SMS zaradených do fronty, cena ${money(r.cost_eur, 3)}`,
        failed.length > 0,
      )
      setBody('')
      setPhones('')
      if (!compact) setContactIds([])
      refreshAll()
      onSent?.()
    } catch (e) {
      toast((e as Error).message, true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {!compact && (
        <>
          <Field label="Príjemcovia z kontaktov">
            <div className="relative">
              <Input value={find} onChange={(e) => setFind(e.target.value)} placeholder="Meno, firma alebo číslo" className="w-full" />
              {find.length >= 2 && found && (
                <div className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded border border-line bg-panel shadow-md">
                  {found.items.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      className="block w-full px-3 py-1.5 text-left hover:bg-hover"
                      onClick={() => {
                        if (!contactIds.includes(c.id)) setContactIds([...contactIds, c.id])
                        setFind('')
                      }}
                    >
                      {c.name} <span className="text-muted">{c.company?.name}</span>
                      {!c.sms_opt_in && <span className="ml-1 text-alert">bez súhlasu so SMS</span>}
                    </button>
                  ))}
                  {found.items.length === 0 && <div className="px-3 py-2 text-muted">Nič sa nenašlo</div>}
                </div>
              )}
            </div>
          </Field>
          {pickedRows.length > 0 && (
            <ul className="divide-y divide-line rounded border border-line">
              {pickedRows.map((c) => (
                <li key={c.id} className="flex items-center justify-between gap-2 px-3 py-1.5">
                  <span className="truncate">
                    {c.name} <span className="num text-muted">{c.phone}</span>
                    {!c.sms_opt_in && <span className="ml-1 text-alert">bez súhlasu</span>}
                  </span>
                  <button type="button" aria-label={`Odobrať ${c.name}`} className="px-1 text-muted hover:text-alert" onClick={() => setContactIds(contactIds.filter((x) => x !== c.id))}>
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Field label="Alebo čísla (oddeľte čiarkou)">
            <Input value={phones} onChange={(e) => setPhones(e.target.value)} placeholder="+421 905 123 456" />
          </Field>
        </>
      )}
      <Field label="Šablóna">
        <Select
          value={tpl}
          onChange={(v) => {
            setTpl(v)
            const t = templates?.find((x) => String(x.id) === v)
            if (t) setBody(t.body)
          }}
          placeholder="Bez šablóny"
          options={(templates ?? []).map((t) => [t.id, t.name])}
        />
      </Field>
      <Field label="Text správy">
        <Textarea rows={compact ? 4 : 5} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Premenné {{contact.first_name}}, {{ticket.number}}, {{agent.name}} sa doplnia pri odoslaní" />
      </Field>
      <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-muted">
        <span className="num">
          {info.units} znakov, {info.encoding}, {info.segments} {info.segments === 1 ? 'časť' : info.segments < 5 ? 'časti' : 'častí'}, zostáva {info.left}
          {recipients > 0 && `, spolu ${money(info.price * recipients, 3)}`}
        </span>
        {info.encoding === 'UCS-2' && (
          <button type="button" className="underline hover:text-ink" onClick={() => setBody(stripDiacritics(body))}>
            Odstrániť diakritiku (160 znakov na správu)
          </button>
        )}
      </div>
      {!compact && (
        <Field label="Kampaň (nepovinné)">
          <Input value={campaign} onChange={(e) => setCampaign(e.target.value)} placeholder="Napr. Pripomienka prehliadky" />
        </Field>
      )}
      <div className="flex justify-end">
        <Button kind="primary" disabled={busy || !body.trim() || recipients === 0} onClick={send}>
          Odoslať {recipients > 1 ? `${recipients} SMS` : 'SMS'}
        </Button>
      </div>
    </div>
  )
}

// ---- page ----------------------------------------------------------------------------------
export function SmsGateway() {
  const meta = useMeta()
  const [f, setF] = useState({ status: [] as string[], direction: '', campaign: '', q: '' })
  const [page, setPage] = useState(1)
  const up = (p: Partial<typeof f>) => {
    setF({ ...f, ...p })
    setPage(1)
  }
  const { data, reload } = useData<{ items: SmsRow[]; total: number }>('/sms', { ...f, page })
  const { data: stats, reload: reloadStats } = useData<Stats>('/sms/stats')
  const pending = useMemo(() => (data?.items ?? []).some((m) => m.status === 'queued' || m.status === 'sent'), [data])
  useEffect(() => {
    if (!pending) return
    const id = setInterval(() => {
      reload()
      reloadStats()
    }, 1500)
    return () => clearInterval(id)
  }, [pending, reload, reloadStats])
  const now = new Date(meta.now)

  const inbound = async () => {
    const m = await api<SmsRow>('/simulate/inbound-sms', { method: 'POST' })
    toast(`Prijatá SMS od ${m.contact?.name ?? m.phone}`)
    refreshAll()
  }

  return (
    <div>
      <PageHeader
        title="SMS brána"
        sub="Simulovaná brána: správy prejdú stavmi vo fronte, odoslaná a doručená, nič sa reálne neposiela"
        actions={<Button onClick={inbound}>Simulovať prijatú SMS</Button>}
      />
      {stats && (
        <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
          {[
            ['Odoslané za 30 dní', stats.sent, ''],
            ['Doručenosť', stats.delivery_rate === null ? 'bez dát' : `${stats.delivery_rate.toLocaleString('sk-SK')} %`, ''],
            ['Nedoručené', stats.by_status.failed ?? 0, (stats.by_status.failed ?? 0) > 0 ? 'text-alert' : ''],
            ['Prijaté odpovede', stats.received, ''],
            ['Cena za 30 dní', money(stats.cost_eur, 2), ''],
          ].map(([l, v, c]) => (
            <div key={String(l)} className="rounded border border-line bg-panel px-4 py-3">
              <div className="text-[13px] text-muted">{l}</div>
              <div className={`num text-xl font-semibold ${c}`}>{v}</div>
            </div>
          ))}
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-[380px_minmax(0,1fr)]">
        <Panel title="Nová správa" className="self-start">
          <Composer />
        </Panel>
        <section className="min-w-0 rounded border border-line bg-panel">
          <header className="border-b border-line px-4 py-2.5 font-semibold">Záznam doručenia</header>
          <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
            <Input value={f.q} onChange={(e) => up({ q: e.target.value })} placeholder="Číslo alebo text" className="w-full sm:w-48" aria-label="Hľadať SMS" />
            <MultiPick label="Stav" values={f.status} onChange={(v) => up({ status: v })} options={Object.entries(SMS_STATUS)} />
            <Select ariaLabel="Smer" value={f.direction} onChange={(v) => up({ direction: v })} placeholder="Oba smery" options={[['out', 'Odoslané'], ['in', 'Prijaté']]} />
            <Select ariaLabel="Kampaň" value={f.campaign} onChange={(v) => up({ campaign: v })} placeholder="Všetky kampane" options={(stats?.campaigns ?? []).map((c) => [c, c])} />
          </div>
          {!data ? (
            <Loading />
          ) : data.items.length === 0 ? (
            <Empty>Žiadne správy.</Empty>
          ) : (
            <ul className="divide-y divide-line">
              {data.items.map((m) => (
                <li key={m.id} className="grid gap-1 px-4 py-2.5 sm:grid-cols-[minmax(0,1fr)_150px]">
                  <div className="min-w-0">
                    <div className="truncate">
                      <span className="text-muted">{m.direction === 'in' ? 'Od' : 'Pre'}</span>{' '}
                      {m.contact ? <Link to={`/contacts/${m.contact.id}`}>{m.contact.name}</Link> : null} <span className="num text-muted">{m.phone}</span>
                      {m.company && <span className="text-muted">, {m.company.name}</span>}
                    </div>
                    <p className="mt-0.5 text-[13px] leading-snug">{m.body}</p>
                    <div className="mt-0.5 text-[12px] text-muted">
                      {m.direction === 'out' && `${m.encoding}, ${m.segments}× časť, ${money(m.cost_eur, 3)}, ${m.provider_ref}`}
                      {m.campaign && `, kampaň ${m.campaign}`}
                      {m.ticket_id && (
                        <>
                          {', '}
                          <Link to={`/tickets/${m.ticket_id}`}>tiket</Link>
                        </>
                      )}
                      {m.agent && `, ${m.agent.name}`}
                    </div>
                  </div>
                  <div className="text-[13px] sm:text-right">
                    <div className={m.status === 'failed' ? 'font-semibold text-alert' : m.status === 'queued' || m.status === 'sent' ? 'font-semibold text-accent' : ''}>{SMS_STATUS[m.status]}</div>
                    {m.error && <div className="text-alert">{m.error}</div>}
                    <div className="text-muted" title={dateTime(m.created_at)}>
                      {ago(m.created_at, now)}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {data && data.total > 0 && <Pager page={page} total={data.total} size={40} onPage={setPage} />}
        </section>
      </div>
    </div>
  )
}
