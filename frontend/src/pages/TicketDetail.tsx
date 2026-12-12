import { useState } from 'react'
import { api, refreshAll, useData, type Template, type TicketDetail as TD } from '../api'
import { ago, dateTime, duration, seconds } from '../format'
import { CHANNEL, OUTCOME, PRIORITY, SLA, SMS_STATUS, STATUS, TIER } from '../labels'
import { Button, Field, Input, Link, Loading, Modal, Panel, Select, SlaText, Tabs, Textarea, go, toast, useMeta, useNames } from '../ui'
import { openDialer } from './Calls'
import { openSms } from './Sms'

export function TicketDetail({ id }: { id: number }) {
  const { data: t, error } = useData<TD>(`/tickets/${id}`)
  const [modal, setModal] = useState<'merge' | 'escalate' | null>(null)
  if (error) return <p className="text-alert">{error}</p>
  if (!t || t.id !== id) return <Loading />
  return (
    <div>
      <div className="mb-1 text-muted">
        <Link to="/tickets">Tikety</Link> / <span className="num">{t.number}</span>
      </div>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold">{t.subject}</h1>
          <p className="mt-0.5 text-muted">
            {t.company ? <Link to={`/companies/${t.company.id}`}>{t.company.name}</Link> : 'Bez firmy'}
            {t.contact && `, ${t.contact.name}`}, {CHANNEL[t.channel].toLowerCase()}, vytvorený {dateTime(t.created_at)}
          </p>
          {t.merged_into && (
            <p className="mt-2 rounded border border-line bg-panel px-3 py-2">
              Tento tiket je zlúčený do <Link to={`/tickets/${t.merged_into.id}`}>{t.merged_into.number}</Link>.
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setModal('merge')}>Zlúčiť</Button>
          <Button onClick={() => setModal('escalate')}>Eskalovať</Button>
          {t.status !== 'resolved' && t.status !== 'closed' ? (
            <Button kind="primary" onClick={() => patch(t.id, { status: 'resolved' }, 'Tiket označený ako vyriešený')}>
              Vyriešiť
            </Button>
          ) : (
            <Button onClick={() => patch(t.id, { status: 'open' }, 'Tiket znovu otvorený')}>Znovu otvoriť</Button>
          )}
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex min-w-0 flex-col gap-4">
          <Conversation t={t} />
          <Composer t={t} />
          <Related t={t} />
        </div>
        <div className="flex flex-col gap-4">
          <Properties t={t} />
          <SlaPanel t={t} />
          <Customer t={t} />
          <Assist t={t} />
          <History t={t} />
        </div>
      </div>
      {modal === 'merge' && <MergeModal t={t} onClose={() => setModal(null)} />}
      {modal === 'escalate' && <EscalateModal t={t} onClose={() => setModal(null)} />}
    </div>
  )
}

async function patch(id: number, body: Record<string, unknown>, msg?: string) {
  try {
    await api(`/tickets/${id}`, { method: 'PATCH', body })
    if (msg) toast(msg)
    refreshAll()
  } catch (e) {
    toast((e as Error).message, true)
  }
}

function Conversation({ t }: { t: TD }) {
  const meta = useMeta()
  const now = new Date(meta.now)
  return (
    <Panel title="Konverzácia" pad={false} actions={<span className="text-[13px] text-muted">{t.messages.length} záznamov</span>}>
      <ol>
        {t.messages.map((m) => {
          if (m.kind === 'system')
            return (
              <li key={m.id} className="border-b border-line px-4 py-2 text-[13px] text-muted last:border-0">
                {m.body} <span className="ml-1">{ago(m.created_at, now)}</span>
              </li>
            )
          const who =
            m.kind === 'customer' ? `${m.author ?? 'Zákazník'}, zákazník` : m.kind === 'note' ? `${m.author ?? 'Systém'}, interná poznámka` : `${m.author ?? 'Systém'}, odpoveď`
          return (
            <li key={m.id} className={`border-b border-line px-4 py-3 last:border-0 ${m.kind === 'note' ? 'bg-[#fbf7ec]' : ''}`}>
              <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-semibold">{who}</span>
                <span className="text-[13px] text-muted" title={dateTime(m.created_at)}>
                  {ago(m.created_at, now)}
                </span>
              </div>
              <p className="whitespace-pre-line leading-relaxed">{m.body}</p>
              {m.attachments.length > 0 && (
                <p className="mt-1.5 text-[13px] text-muted">Prílohy {m.attachments.join(', ')}</p>
              )}
            </li>
          )
        })}
      </ol>
    </Panel>
  )
}

function Composer({ t }: { t: TD }) {
  const meta = useMeta()
  const [kind, setKind] = useState<'reply' | 'note'>('reply')
  const [body, setBody] = useState('')
  const [atts, setAtts] = useState('')
  const [sendEmail, setSendEmail] = useState(true)
  const [sendSms, setSendSms] = useState(false)
  const [after, setAfter] = useState('')
  const [busy, setBusy] = useState(false)
  const { data: templates } = useData<Template[]>('/templates', { channel: 'reply' })
  const { data: kb } = useData<{ items: { id: number; title: string; department_id: number }[] }>('/articles', { department_id: t.department_id, status: 'published' })

  const useTemplate = async (id: string) => {
    if (!id) return
    const r = await api<{ body: string }>(`/templates/${id}/render`, { method: 'POST', body: { ticket_id: t.id } })
    setBody(r.body)
  }
  const send = async () => {
    if (!body.trim()) return
    setBusy(true)
    try {
      await api(`/tickets/${t.id}/messages`, {
        method: 'POST',
        body: {
          kind,
          body,
          attachments: atts.split(',').map((x) => x.trim()).filter(Boolean),
          send_email: sendEmail,
          send_sms: sendSms,
          set_status: after || null,
        },
      })
      toast(kind === 'reply' ? (sendEmail && t.contact ? `Odpoveď odoslaná na ${t.contact.email}` : 'Odpoveď uložená') : 'Poznámka pridaná')
      setBody('')
      setAtts('')
      setAfter('')
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="rounded border border-line bg-panel">
      <div className="px-4 pt-1">
        <Tabs
          value={kind}
          onChange={setKind}
          tabs={[
            ['reply', 'Odpoveď zákazníkovi'],
            ['note', 'Interná poznámka'],
          ]}
        />
      </div>
      <div className="flex flex-col gap-3 p-4">
        <div className="flex flex-wrap gap-2">
          <Select
            ariaLabel="Šablóna"
            value=""
            onChange={useTemplate}
            placeholder="Vložiť šablónu"
            options={(templates ?? []).filter((x) => !x.department_id || x.department_id === t.department_id).map((x) => [x.id, x.name])}
          />
          <Select
            ariaLabel="Článok"
            value=""
            onChange={(v) => {
              const a = kb?.items.find((x) => String(x.id) === v)
              if (a) setBody((b) => `${b}${b ? '\n\n' : ''}Návod nájdete v našej znalostnej báze, článok „${a.title}“.`)
            }}
            placeholder="Odkaz na článok"
            options={(kb?.items ?? []).map((a) => [a.id, a.title])}
          />
        </div>
        <Textarea
          rows={5}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder={kind === 'reply' ? `Odpoveď pre ${t.contact?.name ?? 'zákazníka'}` : 'Vidí ju len tím, zákazník nie'}
          className={kind === 'note' ? 'bg-[#fbf7ec]' : ''}
        />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Input value={atts} onChange={(e) => setAtts(e.target.value)} placeholder="Prílohy, napr. protokol.pdf" className="w-56" aria-label="Prílohy" />
          {kind === 'reply' && (
            <>
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={sendEmail} onChange={(e) => setSendEmail(e.target.checked)} />
                Poslať e-mailom
              </label>
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={sendSms} onChange={(e) => setSendSms(e.target.checked)} />
                Aj SMS
              </label>
            </>
          )}
          <div className="ml-auto flex items-center gap-2">
            <Select
              ariaLabel="Stav po odoslaní"
              value={after}
              onChange={setAfter}
              placeholder="Stav ostane"
              options={Object.entries(STATUS).filter(([k]) => k !== t.status && k !== 'new')}
            />
            <Button kind="primary" onClick={send} disabled={busy || !body.trim()}>
              {kind === 'reply' ? 'Odoslať' : 'Uložiť poznámku'}
            </Button>
          </div>
        </div>
        {meta.me.id !== t.assignee?.id && kind === 'reply' && !t.assignee && (
          <p className="text-[13px] text-muted">Tiket nemá riešiteľa, po odoslaní sa pridelí vám.</p>
        )}
      </div>
    </section>
  )
}

function Properties({ t }: { t: TD }) {
  const meta = useMeta()
  const dept = meta.departments.find((d) => d.id === t.department_id)
  const [tags, setTags] = useState<string | null>(null)
  const agents = meta.agents.filter((a) => a.active && a.department_id === t.department_id)
  return (
    <Panel title="Vlastnosti">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-1">
        <Field label="Stav">
          <Select value={t.status} onChange={(v) => patch(t.id, { status: v }, `Stav ${STATUS[v].toLowerCase()}`)} options={Object.entries(STATUS)} />
        </Field>
        <Field label="Priorita">
          <Select value={t.priority} onChange={(v) => patch(t.id, { priority: v }, `Priorita ${PRIORITY[v].toLowerCase()}, termíny SLA prepočítané`)} options={Object.entries(PRIORITY)} />
        </Field>
        <Field label="Oddelenie">
          <Select value={t.department_id} onChange={(v) => patch(t.id, { department_id: Number(v) }, 'Tiket presunutý')} options={meta.departments.map((d) => [d.id, d.name])} />
        </Field>
        <Field label="Tím">
          <Select value={t.team_id ?? ''} onChange={(v) => v && patch(t.id, { team_id: Number(v) })} placeholder="Bez tímu" options={(dept?.teams ?? []).map((x) => [x.id, x.name])} />
        </Field>
        <Field label="Riešiteľ">
          <Select
            value={t.assignee?.id ?? ''}
            onChange={(v) => patch(t.id, v ? { assignee_id: Number(v) } : { unassign: true }, 'Riešiteľ zmenený')}
            placeholder="Nepridelený"
            options={agents.map((a) => [a.id, a.name])}
          />
        </Field>
        <Field label="Kategória">
          <Select value={t.category} onChange={(v) => patch(t.id, { category: v })} options={[...new Set([t.category, ...(dept?.categories ?? [])])].map((c) => [c, c])} />
        </Field>
        <Field label="Štítky" className="col-span-2 xl:col-span-1">
          <Input
            value={tags ?? t.tags.join(', ')}
            onChange={(e) => setTags(e.target.value)}
            onBlur={() => {
              if (tags === null) return
              patch(t.id, { tags: tags.split(',').map((x) => x.trim()).filter(Boolean) }, 'Štítky uložené')
              setTags(null)
            }}
          />
        </Field>
      </div>
      {meta.me.id !== t.assignee?.id && (
        <Button small className="mt-3" onClick={() => patch(t.id, { assignee_id: meta.me.id }, 'Tiket prevzatý')}>
          Prevziať tiket
        </Button>
      )}
    </Panel>
  )
}

function SlaPanel({ t }: { t: TD }) {
  const row = (label: string, c: TD['sla']['first_response'], done: string | null) => {
    const cls = c.state === 'breached' ? 'text-alert font-semibold' : c.state === 'at_risk' ? 'text-warn font-semibold' : ''
    return (
      <div className="flex items-baseline justify-between gap-2 py-1.5">
        <span className="text-muted">{label}</span>
        <span className={`num text-right ${cls}`}>
          {done && (c.state === 'met' || c.state === 'breached')
            ? `${SLA[c.state]} ${dateTime(done)}`
            : c.remaining_min !== null
              ? c.remaining_min < 0
                ? `po termíne ${duration(-c.remaining_min)}`
                : `zostáva ${duration(c.remaining_min)}`
              : SLA[c.state]}
          <span className="block text-[12px] font-normal text-muted">termín {dateTime(c.due)}</span>
        </span>
      </div>
    )
  }
  return (
    <Panel title="SLA" actions={<SlaText sla={t.sla} />}>
      <div className="divide-y divide-line">
        {row('Prvá odpoveď', t.sla.first_response, t.first_responded_at)}
        {row('Vyriešenie', t.sla.resolution, t.resolved_at)}
      </div>
      <p className="mt-2 text-[13px] text-muted">
        Zmluva {TIER[t.company?.tier ?? 'standard']}, priorita {PRIORITY[t.priority].toLowerCase()}.{' '}
        {t.sla.calendar === 'business'
          ? `Čas beží v pracovných hodinách, mimo nich a cez sviatky stojí${t.sla.clock_running === false ? ' (teraz stojí)' : ''}.`
          : 'Čas beží nonstop.'}{' '}
        V stave „čaká na zákazníka“ sa čas vyriešenia zastaví.
      </p>
    </Panel>
  )
}

function Customer({ t }: { t: TD }) {
  if (!t.company && !t.contact) return null
  return (
    <Panel title="Zákazník">
      {t.company && (
        <p className="font-semibold">
          <Link to={`/companies/${t.company.id}`}>{t.company.name}</Link>
        </p>
      )}
      {t.contact && (
        <div className="mt-1 text-muted">
          <Link to={`/contacts/${t.contact.id}`}>{t.contact.name}</Link>
          <div>{t.contact.email}</div>
          <div className="num">{t.contact.phone}</div>
        </div>
      )}
      {t.contact && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button small onClick={() => openDialer({ phone: t.contact!.phone, contactId: t.contact!.id, contactName: t.contact!.name, ticketId: t.id })}>
            Zavolať
          </Button>
          <Button small onClick={() => openSms({ contactId: t.contact!.id, name: t.contact!.name, ticketId: t.id })}>
            Poslať SMS
          </Button>
        </div>
      )}
      {t.other_open.length > 0 && (
        <div className="mt-3 border-t border-line pt-2">
          <div className="mb-1 text-[13px] text-muted">Ďalšie otvorené tikety firmy</div>
          {t.other_open.map((o) => (
            <div key={o.id} className="truncate">
              <Link to={`/tickets/${o.id}`}>
                <span className="num text-muted">{o.number}</span> {o.subject}
              </Link>
            </div>
          ))}
        </div>
      )}
    </Panel>
  )
}

function Assist({ t }: { t: TD }) {
  const meta = useMeta()
  const [res, setRes] = useState<{ text: string; engine: string; mode: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async (mode: string) => {
    setBusy(true)
    try {
      const r = await api<{ text: string; engine: string }>(`/tickets/${t.id}/assist`, { method: 'POST', body: { mode } })
      setRes({ ...r, mode })
    } finally {
      setBusy(false)
    }
  }
  return (
    <Panel title="Asistent">
      <div className="flex flex-wrap gap-2">
        <Button small onClick={() => run('summary')} disabled={busy}>
          Zhrnúť tiket
        </Button>
        <Button small onClick={() => run('draft')} disabled={busy}>
          Návrh odpovede
        </Button>
      </div>
      {res && (
        <div className="mt-3">
          <p className="whitespace-pre-line rounded bg-field p-3 text-[13px] leading-relaxed">{res.text}</p>
          <p className="mt-1.5 text-[12px] text-muted">Vytvorené cez {res.engine}</p>
          {res.mode === 'draft' && (
            <Button
              small
              className="mt-2"
              onClick={() => {
                navigator.clipboard?.writeText(res.text)
                toast('Návrh skopírovaný, vložte ho do odpovede')
              }}
            >
              Kopírovať
            </Button>
          )}
        </div>
      )}
      {!meta.ai_available && <p className="mt-2 text-[12px] text-muted">Claude je vypnutý, odpovedá jednoduchý pravidlový asistent.</p>}
    </Panel>
  )
}

function Related({ t }: { t: TD }) {
  const meta = useMeta()
  const now = new Date(meta.now)
  if (!t.emails.length && !t.sms.length && !t.calls.length && !t.merged_children.length) return null
  return (
    <Panel title="Súvisiace" pad={false}>
      <ul className="divide-y divide-line">
        {t.merged_children.map((c) => (
          <li key={`m${c.id}`} className="px-4 py-2">
            Zlúčený tiket <Link to={`/tickets/${c.id}`}>{c.number}</Link> <span className="text-muted">{c.subject}</span>
          </li>
        ))}
        {t.emails.map((e) => (
          <li key={`e${e.id}`} className="flex justify-between gap-2 px-4 py-2">
            <span className="truncate">
              {e.direction === 'in' ? 'Prijatý e-mail' : 'Odoslaný e-mail'} <Link to={`/inbox/${e.id}`}>{e.subject}</Link>
            </span>
            <span className="shrink-0 text-muted">{ago(e.created_at, now)}</span>
          </li>
        ))}
        {t.sms.map((m) => (
          <li key={`s${m.id}`} className="flex justify-between gap-2 px-4 py-2">
            <span className="truncate">
              {m.direction === 'in' ? 'Prijatá SMS' : `SMS, ${SMS_STATUS[m.status].toLowerCase()}`} <span className="text-muted">{m.body}</span>
            </span>
            <span className="shrink-0 text-muted">{ago(m.created_at, now)}</span>
          </li>
        ))}
        {t.calls.map((c) => (
          <li key={`c${c.id}`} className="flex justify-between gap-2 px-4 py-2">
            <span className="truncate">
              {c.direction === 'in' ? 'Prichádzajúci hovor' : 'Odchádzajúci hovor'}, {OUTCOME[c.outcome].toLowerCase()}, {seconds(c.duration_s)}{' '}
              <span className="text-muted">{c.notes}</span>
            </span>
            <span className="shrink-0 text-muted">{ago(c.started_at, now)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function History({ t }: { t: TD }) {
  const [all, setAll] = useState(false)
  const rows = all ? t.history : t.history.slice(0, 5)
  return (
    <Panel title="História zmien" pad={false}>
      <ul className="divide-y divide-line text-[13px]">
        {rows.map((h, i) => (
          <li key={i} className="px-4 py-2">
            <div>{h.summary}</div>
            <div className="text-muted">
              {h.actor}, {dateTime(h.at)}
            </div>
          </li>
        ))}
      </ul>
      {t.history.length > 5 && (
        <button type="button" className="w-full border-t border-line px-4 py-2 text-left text-muted hover:bg-hover" onClick={() => setAll(!all)}>
          {all ? 'Menej' : `Všetkých ${t.history.length} záznamov`}
        </button>
      )}
    </Panel>
  )
}

function MergeModal({ t, onClose }: { t: TD; onClose: () => void }) {
  const [q, setQ] = useState(t.company?.name ?? '')
  const [target, setTarget] = useState<number | null>(null)
  const { data } = useData<{ items: { id: number; number: string; subject: string; status: string; company: { name: string } | null }[] }>('/tickets', {
    q,
    scope: 'department',
    page_size: 10,
  })
  const items = (data?.items ?? []).filter((x) => x.id !== t.id)
  const run = async () => {
    if (!target) return
    try {
      await api(`/tickets/${t.id}/merge`, { method: 'POST', body: { target_id: target } })
      toast(`${t.number} zlúčený`)
      onClose()
      refreshAll()
      go(`/tickets/${target}`)
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title={`Zlúčiť ${t.number} do iného tiketu`} onClose={onClose}>
      <p className="mb-3 text-muted">Tento tiket sa uzavrie a odkaz naň sa pridá do vybraného tiketu. Štítky sa spoja.</p>
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Hľadať tiket" className="mb-2 w-full" />
      <ul className="max-h-72 divide-y divide-line overflow-auto rounded border border-line">
        {items.map((x) => (
          <li key={x.id}>
            <label className="flex cursor-pointer gap-2 px-3 py-2 hover:bg-hover">
              <input type="radio" name="target" checked={target === x.id} onChange={() => setTarget(x.id)} />
              <span className="min-w-0">
                <span className="num text-muted">{x.number}</span> {x.subject}
                <span className="block truncate text-[13px] text-muted">
                  {x.company?.name}, {STATUS[x.status].toLowerCase()}
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Zrušiť</Button>
        <Button kind="primary" disabled={!target} onClick={run}>
          Zlúčiť
        </Button>
      </div>
    </Modal>
  )
}

function EscalateModal({ t, onClose }: { t: TD; onClose: () => void }) {
  const meta = useMeta()
  const names = useNames()
  const [dept, setDept] = useState(String(meta.departments.find((d) => d.id !== t.department_id)?.id ?? ''))
  const [reason, setReason] = useState('')
  const [prio, setPrio] = useState(t.priority === 'urgent' ? 'urgent' : 'high')
  const run = async () => {
    try {
      await api(`/tickets/${t.id}/escalate`, { method: 'POST', body: { department_id: Number(dept), reason, priority: prio } })
      toast(`Eskalované do oddelenia ${names.dept(Number(dept))}`)
      onClose()
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title={`Eskalovať ${t.number}`} onClose={onClose}>
      <div className="flex flex-col gap-3">
        <p className="text-muted">Teraz rieši {names.dept(t.department_id)}. Tiket dostane vedúci tímu cieľového oddelenia.</p>
        <Field label="Do oddelenia">
          <Select value={dept} onChange={setDept} options={meta.departments.filter((d) => d.id !== t.department_id).map((d) => [d.id, d.name])} />
        </Field>
        <Field label="Nová priorita">
          <Select value={prio} onChange={setPrio} options={Object.entries(PRIORITY)} />
        </Field>
        <Field label="Dôvod (uloží sa ako interná poznámka)">
          <Textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Zrušiť</Button>
        <Button kind="primary" disabled={reason.trim().length < 3} onClick={run}>
          Eskalovať
        </Button>
      </div>
    </Modal>
  )
}
