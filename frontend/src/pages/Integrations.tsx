import { useState } from 'react'
import { api, refreshAll, useData } from '../api'
import { dateTime } from '../format'
import { Button, Field, Input, Loading, Modal, Panel, toast, useMeta } from '../ui'

type Hook = {
  id: number
  name: string
  url: string
  events: string[]
  active: boolean
  secret: string
  delivered: number
  pending: number
  failed: number
}
type Delivery = {
  id: number
  webhook_id: number
  event: string
  status: 'pending' | 'delivered' | 'failed'
  attempts: number
  response_code: number | null
  error: string | null
  next_attempt_at: string | null
  created_at: string
  delivered_at: string | null
  subject: string | null
}
type MailStatus = {
  enabled: boolean
  smtp: string | null
  inbox_api: string | null
  last_poll: string | null
  last_error: string | null
  sent: number
  queued: number
  failed: number
  received: number
}

const DELIVERY: Record<Delivery['status'], [string, string]> = {
  delivered: ['doručené', 'text-ok'],
  pending: ['čaká na opakovanie', 'text-warn'],
  failed: ['zlyhalo', 'text-alert font-semibold'],
}

export function Integrations() {
  const meta = useMeta()
  const isAdmin = meta.me.role === 'admin'
  return (
    <div className="grid gap-4">
      <MailServer canRetry={meta.me.role !== 'agent'} />
      <Webhooks isAdmin={isAdmin} />
      <Deliveries canRetry={meta.me.role !== 'agent'} />
    </div>
  )
}

function MailServer({ canRetry }: { canRetry: boolean }) {
  const { data } = useData<MailStatus>('/integrations/mail')
  if (!data) return <Loading />
  const retry = async () => {
    const r = await api<{ queued: number }>('/integrations/mail/retry-failed', { method: 'POST' })
    toast(`${r.queued} e-mailov znova vo fronte na odoslanie`)
    refreshAll()
  }
  return (
    <Panel
      title="E-mailový server"
      actions={
        data.enabled && (
          <a className="text-[13px] underline" href="http://localhost:8025" target="_blank" rel="noreferrer">
            Otvoriť Mailpit
          </a>
        )
      }
    >
      {data.enabled ? (
        <>
          <dl className="grid gap-x-6 gap-y-1 text-[14px] sm:grid-cols-[max-content_1fr]">
            <dt className="text-muted">Odchádzajúca pošta</dt>
            <dd>SMTP {data.smtp}</dd>
            <dt className="text-muted">Prichádzajúca pošta</dt>
            <dd>Mailpit API {data.inbox_api ?? 'nenastavené'}, kontrola každé 3 sekundy</dd>
            <dt className="text-muted">Posledná kontrola</dt>
            <dd>{data.last_poll ? dateTime(data.last_poll) : 'ešte neprebehla'}</dd>
          </dl>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Odoslané cez SMTP" value={data.sent} />
            <Stat label="Čaká na odoslanie" value={data.queued} />
            <Stat label="Chyba pri odoslaní" value={data.failed} alert={data.failed > 0} />
            <Stat label="Prijaté zo servera" value={data.received} />
          </div>
          {data.last_error && <p className="mt-3 text-[13px] text-alert">Posledná chyba: {data.last_error}</p>}
          {canRetry && data.failed > 0 && (
            <Button small className="mt-3" onClick={retry}>
              Znova odoslať neúspešné
            </Button>
          )}
        </>
      ) : (
        <p className="text-[14px] text-muted">
          Server nie je nastavený, e-maily zostávajú len v databáze ukážky. Spustite celé prostredie príkazom docker compose up, potom CRM posiela poštu cez SMTP do Mailpitu a odpovede zákazníkov načíta späť.
        </p>
      )}
    </Panel>
  )
}

function Stat({ label, value, alert }: { label: string; value: number; alert?: boolean }) {
  return (
    <div className="rounded border border-line px-3 py-2">
      <div className="text-[13px] text-muted">{label}</div>
      <div className={`num text-xl ${alert ? 'text-alert font-semibold' : ''}`}>{value}</div>
    </div>
  )
}

function Webhooks({ isAdmin }: { isAdmin: boolean }) {
  const { data } = useData<{ items: Hook[]; events: Record<string, string> }>('/integrations/webhooks')
  const [adding, setAdding] = useState(false)
  if (!data) return <Loading />
  const toggle = async (h: Hook) => {
    await api(`/integrations/webhooks/${h.id}`, { method: 'PATCH', body: { active: !h.active } })
    toast(`Webhook ${h.name} ${h.active ? 'vypnutý' : 'zapnutý'}`)
    refreshAll()
  }
  const test = async (h: Hook) => {
    const d = await api<Delivery>(`/integrations/webhooks/${h.id}/test`, { method: 'POST' })
    toast(d.status === 'delivered' ? `Test doručený, odpoveď ${d.response_code}` : `Test nedoručený: ${d.error ?? d.response_code}`, d.status !== 'delivered')
    refreshAll()
  }
  return (
    <Panel title="Webhooky" actions={isAdmin && <Button small kind="primary" onClick={() => setAdding(true)}>Pridať webhook</Button>} pad={false}>
      <ul className="divide-y divide-line">
        {data.items.map((h) => (
          <li key={h.id} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
            <div className="min-w-0">
              <p className="font-semibold">
                {h.name} <span className={`ml-1 text-[13px] font-normal ${h.active ? 'text-ok' : 'text-muted'}`}>{h.active ? 'zapnutý' : 'vypnutý'}</span>
              </p>
              <p className="num break-all text-[13px] text-muted">POST {h.url}</p>
              <p className="mt-1 text-[13px]">Udalosti: {h.events.map((e) => data.events[e] ?? e).join(', ')}</p>
              <p className="text-[13px] text-muted">
                Podpis HMAC-SHA256, kľúč {h.secret}. Doručené {h.delivered}, čaká {h.pending}, zlyhalo {h.failed}.
              </p>
            </div>
            {isAdmin && (
              <div className="flex gap-2">
                <Button small onClick={() => test(h)}>Poslať test</Button>
                <Button small onClick={() => toggle(h)}>{h.active ? 'Vypnúť' : 'Zapnúť'}</Button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <p className="border-t border-line px-4 py-3 text-[13px] text-muted">
        Každá udalosť sa uloží spolu so zmenou, ktorá ju vyvolala, a pošle sa na pozadí. Pri chybe sa pokus opakuje po 30 s, 2 min, 10 min a 1 h, potom sa doručenie označí ako zlyhané.
      </p>
      {adding && <NewHook events={data.events} onClose={() => setAdding(false)} />}
    </Panel>
  )
}

function NewHook({ events, onClose }: { events: Record<string, string>; onClose: () => void }) {
  const [f, setF] = useState({ name: '', url: 'https://', events: ['ticket.created'] as string[] })
  const [created, setCreated] = useState<Hook | null>(null)
  const save = async () => {
    try {
      const h = await api<Hook>('/integrations/webhooks', { method: 'POST', body: f })
      setCreated(h)
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  const flip = (e: string) => setF({ ...f, events: f.events.includes(e) ? f.events.filter((x) => x !== e) : [...f.events, e] })
  if (created)
    return (
      <Modal title="Webhook pridaný" onClose={onClose}>
        <p className="text-[14px]">Podpisový kľúč sa zobrazí len teraz. Uložte ho do prijímajúceho systému:</p>
        <p className="num mt-2 rounded border border-line bg-hover px-3 py-2 break-all">{created.secret}</p>
        <div className="mt-4 text-right">
          <Button kind="primary" onClick={onClose}>Hotovo</Button>
        </div>
      </Modal>
    )
  return (
    <Modal title="Nový webhook" onClose={onClose}>
      <div className="grid gap-3">
        <Field label="Názov">
          <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Napríklad účtovný systém" />
        </Field>
        <Field label="URL">
          <Input value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} />
        </Field>
        <fieldset>
          <legend className="mb-1 text-[13px] text-muted">Udalosti</legend>
          {Object.entries(events)
            .filter(([e]) => e !== 'webhook.test')
            .map(([e, label]) => (
              <label key={e} className="mr-4 inline-flex items-center gap-2 text-[14px]">
                <input type="checkbox" checked={f.events.includes(e)} onChange={() => flip(e)} />
                {label}
              </label>
            ))}
        </fieldset>
        <div className="text-right">
          <Button kind="primary" onClick={save} disabled={f.name.length < 2 || f.events.length === 0}>Pridať</Button>
        </div>
      </div>
    </Modal>
  )
}

function Deliveries({ canRetry }: { canRetry: boolean }) {
  const { data } = useData<{ items: Delivery[] }>('/integrations/deliveries', { limit: 30 })
  if (!data) return <Loading />
  const retry = async (d: Delivery) => {
    const r = await api<Delivery>(`/integrations/deliveries/${d.id}/retry`, { method: 'POST' })
    toast(r.status === 'delivered' ? 'Doručené' : `Stále nedoručené: ${r.error ?? r.response_code}`, r.status !== 'delivered')
    refreshAll()
  }
  return (
    <Panel title="Posledné doručenia" pad={false}>
      {data.items.length === 0 ? (
        <p className="px-4 py-3 text-[14px] text-muted">Zatiaľ žiadne. Vytvorte alebo eskalujte tiket a doručenie sa tu objaví.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[14px]">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Čas</th>
                <th className="px-2 py-2 font-normal">Udalosť</th>
                <th className="px-2 py-2 font-normal">Tiket</th>
                <th className="px-2 py-2 font-normal">Stav</th>
                <th className="px-2 py-2 font-normal">Pokusy</th>
                <th className="w-full px-2 py-2 font-normal">Odpoveď</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.items.map((d) => (
                <tr key={d.id} className="border-b border-line last:border-0">
                  <td className="num whitespace-nowrap px-4 py-1.5">{dateTime(d.created_at)}</td>
                  <td className="whitespace-nowrap px-2 py-1.5">{d.event}</td>
                  <td className="num whitespace-nowrap px-2 py-1.5">{d.subject ?? ''}</td>
                  <td className={`whitespace-nowrap px-2 py-1.5 ${DELIVERY[d.status][1]}`}>{DELIVERY[d.status][0]}</td>
                  <td className="num px-2 py-1.5">{d.attempts}</td>
                  <td className="max-w-0 truncate px-2 py-1.5 text-muted" title={d.error ?? undefined}>
                    {d.response_code ? `HTTP ${d.response_code}` : (d.error ?? '')}
                    {d.status === 'pending' && d.next_attempt_at ? `, ďalší pokus ${dateTime(d.next_attempt_at)}` : ''}
                  </td>
                  <td className="whitespace-nowrap px-4 py-1.5 text-right">
                    {canRetry && d.status !== 'delivered' && (
                      <Button small onClick={() => retry(d)}>Skúsiť znova</Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
