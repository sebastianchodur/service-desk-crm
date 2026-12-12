import { useState } from 'react'
import { api, refreshAll, useData, type CompanyRef, type ContactRef, type Ref, type Template } from '../api'
import { ago, dateTime } from '../format'
import { PRIORITY } from '../labels'
import { Button, Empty, Field, Input, Link, Loading, Modal, PageHeader, Select, Textarea, go, toast, useMeta } from '../ui'

type Mail = {
  id: number
  thread_key: string
  direction: string
  folder: string
  mailbox_department_id: number
  from: string
  to: string
  cc: string
  subject: string
  preview: string
  read: boolean
  starred: boolean
  company: CompanyRef | null
  contact: ContactRef | null
  agent: Ref | null
  ticket_id: number | null
  attachments: string[]
  created_at: string
  transport?: string
  transport_error?: string | null
}
type MailFull = Mail & { body: string; thread: (Mail & { body: string })[] }

const TRANSPORT: Record<string, string> = {
  queued: 'čaká na odoslanie',
  smtp: 'odoslané cez SMTP',
  smtp_failed: 'SMTP chyba',
  mailpit: 'prijaté zo servera',
}

const FOLDERS: [string, string][] = [
  ['inbox', 'Prijaté'],
  ['starred', 'S hviezdičkou'],
  ['sent', 'Odoslané'],
  ['draft', 'Koncepty'],
  ['archive', 'Archív'],
]

type Draft = { to?: string; subject?: string; body?: string; contact_id?: number; ticket_id?: number; reply_to_id?: number; mailbox?: number }

export function Inbox({ emailId }: { emailId: number | null }) {
  const meta = useMeta()
  const [folder, setFolder] = useState('inbox')
  const [mailbox, setMailbox] = useState('')
  const [unread, setUnread] = useState(false)
  const [linked, setLinked] = useState('')
  const [q, setQ] = useState('')
  const [compose, setCompose] = useState<Draft | null>(null)
  const { data } = useData<{ items: Mail[]; total: number; counts: Record<string, number> }>('/emails', { folder, mailbox, unread, linked, q, page_size: 60 })
  const boxes = meta.departments.filter((d) => meta.visible_departments.includes(d.id))
  const now = new Date(meta.now)

  const simulate = async () => {
    const r = await api<{ email_id: number | null; ticket_id: number | null; department?: string; rule?: string | null; via: string; to?: string }>('/simulate/inbound-email', { method: 'POST' })
    if (r.via === 'smtp') {
      toast(`Zákazník poslal e-mail cez SMTP na ${r.to}. CRM ho zo servera načíta do pár sekúnd.`)
      setTimeout(refreshAll, 4000)
      return
    }
    toast(r.rule ? `Nový e-mail, pravidlo „${r.rule}“ ho poslalo do oddelenia ${r.department} a založilo tiket` : `Nový e-mail v schránke ${r.department}, bez pravidla`)
    refreshAll()
    if (r.email_id) go(`/inbox/${r.email_id}`)
  }

  return (
    <div>
      <PageHeader
        title="E-maily"
        sub="Zdieľané schránky oddelení"
        actions={
          <>
            <Button onClick={simulate}>Simulovať prijatý e-mail</Button>
            <Button kind="primary" onClick={() => setCompose({})}>
              Napísať e-mail
            </Button>
          </>
        }
      />
      <div className="grid gap-4 lg:grid-cols-[200px_minmax(0,1fr)]">
        <nav className="flex flex-col gap-3">
          <ul className="flex flex-wrap gap-1 lg:flex-col">
            {FOLDERS.map(([k, l]) => (
              <li key={k}>
                <button
                  type="button"
                  onClick={() => {
                    setFolder(k)
                    go('/inbox')
                  }}
                  className={`flex w-full justify-between gap-3 rounded px-3 py-1.5 text-left ${folder === k ? 'bg-panel font-semibold shadow-[inset_0_0_0_1px_var(--color-line)]' : 'hover:bg-panel'}`}
                >
                  {l}
                  {k === 'inbox' && data?.counts.unread ? <span className="num">{data.counts.unread}</span> : null}
                </button>
              </li>
            ))}
          </ul>
          <Select ariaLabel="Schránka" value={mailbox} onChange={setMailbox} placeholder={boxes.length > 1 ? 'Všetky schránky' : boxes[0]?.mailbox} options={boxes.map((d) => [d.id, d.mailbox])} />
        </nav>
        <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
          <section className={`min-w-0 rounded border border-line bg-panel ${emailId ? 'hidden xl:block' : ''}`}>
            <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Hľadať v e-mailoch" className="min-w-0 flex-1" aria-label="Hľadať v e-mailoch" />
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={unread} onChange={(e) => setUnread(e.target.checked)} />
                Neprečítané
              </label>
              <Select ariaLabel="Prepojenie" value={linked} onChange={setLinked} placeholder="S tiketom aj bez" options={[['ticket', 'S tiketom'], ['none', 'Bez tiketu']]} />
            </div>
            {!data ? (
              <Loading />
            ) : data.items.length === 0 ? (
              <Empty>Priečinok je prázdny.</Empty>
            ) : (
              <ul className="max-h-[calc(100vh-240px)] divide-y divide-line overflow-auto">
                {data.items.map((m) => (
                  <li key={m.id}>
                    <a href={`#/inbox/${m.id}`} className={`block px-4 py-2.5 hover:bg-hover ${emailId === m.id ? 'bg-field' : ''}`}>
                      <div className="flex items-baseline justify-between gap-2">
                        <span className={`truncate ${!m.read ? 'font-semibold' : ''}`}>
                          {m.direction === 'in' ? m.from.replace(/ <.*>/, '') : `Pre ${m.to}`}
                        </span>
                        <span className="shrink-0 text-[13px] text-muted">{ago(m.created_at, now)}</span>
                      </div>
                      <div className={`truncate ${!m.read ? 'font-semibold' : ''}`}>
                        {m.starred && <span aria-label="hviezdička">★ </span>}
                        {m.subject}
                      </div>
                      <div className="truncate text-[13px] text-muted">
                        {m.ticket_id ? 'tiket, ' : ''}
                        {m.attachments.length ? 'príloha, ' : ''}
                        {m.preview}
                      </div>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>
          {emailId ? <Reader id={emailId} onReply={setCompose} /> : <div className="hidden rounded border border-dashed border-line xl:flex xl:items-center xl:justify-center xl:text-muted">Vyberte e-mail zo zoznamu</div>}
        </div>
      </div>
      {compose && <Composer draft={compose} onClose={() => setCompose(null)} />}
    </div>
  )
}

type Suggestion = {
  email_id: number
  department_id: number
  department_name: string
  category: string
  priority: string
  reason: string
  engine: 'rules' | 'claude'
}

function Reader({ id, onReply }: { id: number; onReply: (d: Draft) => void }) {
  const meta = useMeta()
  const { data: m } = useData<MailFull>(`/emails/${id}`)
  const [sug, setSug] = useState<Suggestion | null>(null)
  if (!m || m.id !== id) return <Loading />
  const suggestion = sug?.email_id === id ? sug : null
  const toTicket = async (s?: Suggestion) => {
    const body = s ? { department_id: s.department_id, category: s.category, priority: s.priority } : {}
    const r = await api<{ ticket_id: number }>(`/emails/${id}/to-ticket`, { method: 'POST', body })
    toast('Tiket vytvorený z e-mailu')
    refreshAll()
    go(`/tickets/${r.ticket_id}`)
  }
  const suggest = async () => {
    const r = await api<Omit<Suggestion, 'email_id'>>(`/emails/${id}/triage`, { method: 'POST' })
    setSug({ ...r, email_id: id })
  }
  const setFlag = async (body: Record<string, unknown>, msg: string) => {
    await api(`/emails/${id}`, { method: 'PATCH', body })
    toast(msg)
    refreshAll()
  }
  const last = m.thread[m.thread.length - 1] ?? m
  return (
    <section className="min-w-0 rounded border border-line bg-panel">
      <header className="flex flex-wrap items-start justify-between gap-2 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <a href="#/inbox" className="mb-1 block text-muted xl:hidden">
            Späť na zoznam
          </a>
          <h2 className="font-semibold">{m.subject}</h2>
          <p className="text-[13px] text-muted">
            {m.company ? <Link to={`/companies/${m.company.id}`}>{m.company.name}</Link> : 'Neznámy odosielateľ'}
            {m.ticket_id && (
              <>
                {', '}
                <Link to={`/tickets/${m.ticket_id}`}>otvoriť tiket</Link>
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            small
            kind="primary"
            onClick={() =>
              onReply({
                to: last.direction === 'in' ? last.from.replace(/.*<(.*)>/, '$1') : last.to,
                subject: m.subject.startsWith('Re:') ? m.subject : `Re: ${m.subject}`,
                contact_id: m.contact?.id,
                ticket_id: m.ticket_id ?? undefined,
                reply_to_id: m.id,
                mailbox: m.mailbox_department_id,
                body: `\n\n${meta.me.name}\n\n--- ${dateTime(last.created_at)} napísal(a) ${last.from}\n${last.body.split('\n').map((l) => `> ${l}`).join('\n')}`,
              })
            }
          >
            Odpovedať
          </Button>
          {!m.ticket_id && m.direction === 'in' && (
            <>
              <Button small onClick={suggest}>
                Navrhnúť zatriedenie
              </Button>
              <Button small onClick={() => toTicket()}>
                Vytvoriť tiket
              </Button>
            </>
          )}
          <Button small kind="ghost" onClick={() => setFlag({ starred: !m.starred }, m.starred ? 'Hviezdička odobratá' : 'Označené hviezdičkou')}>
            {m.starred ? 'Bez hviezdičky' : 'Hviezdička'}
          </Button>
          {m.folder !== 'archive' && (
            <Button small kind="ghost" onClick={() => setFlag({ folder: 'archive' }, 'Presunuté do archívu')}>
              Archivovať
            </Button>
          )}
          <Button small kind="ghost" onClick={() => setFlag({ read: false }, 'Označené ako neprečítané')}>
            Neprečítané
          </Button>
        </div>
      </header>
      {suggestion && !m.ticket_id && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-hover px-4 py-3 text-[14px]">
          <p>
            <b>
              {suggestion.department_name}, {suggestion.category}, priorita {PRIORITY[suggestion.priority].toLowerCase()}
            </b>
            <span className="block text-[13px] text-muted">
              {suggestion.engine === 'claude' ? 'Navrhol Claude' : 'Navrhli pravidlá bez AI'}: {suggestion.reason}
            </span>
          </p>
          <Button small kind="primary" onClick={() => toTicket(suggestion)}>
            Vytvoriť tiket podľa návrhu
          </Button>
        </div>
      )}
      <ol className="divide-y divide-line">
        {m.thread.map((x) => (
          <li key={x.id} className={`px-4 py-3 ${x.direction === 'out' ? 'bg-hover' : ''}`}>
            <div className="mb-2 flex flex-wrap justify-between gap-2 text-[13px]">
              <span>
                <b>{x.from}</b>
                <span className="text-muted"> pre {x.to}</span>
                {x.cc && <span className="text-muted">, kópia {x.cc}</span>}
              </span>
              <span className="text-muted">
                {dateTime(x.created_at)}
                {x.transport && TRANSPORT[x.transport] && <span className={x.transport === 'smtp_failed' ? 'text-alert' : ''} title={x.transport_error ?? undefined}>, {TRANSPORT[x.transport]}</span>}
              </span>
            </div>
            <p className="whitespace-pre-line leading-relaxed">{x.body}</p>
            {x.attachments.length > 0 && <p className="mt-2 text-[13px] text-muted">Prílohy {x.attachments.join(', ')}</p>}
          </li>
        ))}
      </ol>
    </section>
  )
}

export function Composer({ draft, onClose }: { draft: Draft; onClose: () => void }) {
  const meta = useMeta()
  const boxes = meta.departments.filter((d) => meta.visible_departments.includes(d.id))
  const [f, setF] = useState({
    mailbox: String(draft.mailbox ?? meta.me.department_id),
    to: draft.to ?? '',
    cc: '',
    subject: draft.subject ?? '',
    body: draft.body ?? '',
    attachments: '',
    contact_id: draft.contact_id,
    template_id: '',
  })
  const [find, setFind] = useState('')
  const { data: templates } = useData<Template[]>('/templates', { channel: 'email' })
  const { data: found } = useData<{ items: { id: number; name: string; email: string; company: { name: string } | null }[] }>(find.length >= 2 ? '/contacts' : null, {
    q: find,
    page_size: 6,
  })
  const useTpl = async (id: string) => {
    setF((x) => ({ ...x, template_id: id }))
    if (!id) return
    const r = await api<{ subject: string; body: string }>(`/templates/${id}/render`, { method: 'POST', body: { contact_id: f.contact_id ?? null, ticket_id: draft.ticket_id ?? null } })
    setF((x) => ({ ...x, subject: r.subject || x.subject, body: r.body }))
  }
  const send = async (asDraft: boolean) => {
    try {
      await api('/emails', {
        method: 'POST',
        body: {
          mailbox_department_id: Number(f.mailbox),
          to: f.to,
          cc: f.cc,
          subject: f.subject,
          body: f.body,
          contact_id: f.contact_id ?? null,
          ticket_id: draft.ticket_id ?? null,
          reply_to_id: draft.reply_to_id ?? null,
          template_id: f.template_id ? Number(f.template_id) : null,
          attachments: f.attachments.split(',').map((x) => x.trim()).filter(Boolean),
          draft: asDraft,
        },
      })
      toast(asDraft ? 'Koncept uložený' : `E-mail odoslaný na ${f.to}`)
      onClose()
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title={draft.reply_to_id ? 'Odpoveď' : 'Nový e-mail'} onClose={onClose} wide>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Odoslať zo schránky">
          <Select value={f.mailbox} onChange={(v) => setF({ ...f, mailbox: v })} options={boxes.map((d) => [d.id, `${d.name}, ${d.mailbox}`])} />
        </Field>
        <Field label="Šablóna">
          <Select value={f.template_id} onChange={useTpl} placeholder="Bez šablóny" options={(templates ?? []).map((t) => [t.id, t.name])} />
        </Field>
        <Field label="Komu" className="relative">
          <Input
            value={f.to}
            onChange={(e) => {
              setF({ ...f, to: e.target.value, contact_id: undefined })
              setFind(e.target.value)
            }}
            placeholder="E-mail alebo meno kontaktu"
          />
          {find.length >= 2 && found && found.items.length > 0 && (
            <div className="absolute top-full z-20 mt-1 w-full rounded border border-line bg-panel shadow-md">
              {found.items.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className="block w-full px-3 py-1.5 text-left hover:bg-hover"
                  onClick={() => {
                    setF({ ...f, to: c.email, contact_id: c.id })
                    setFind('')
                  }}
                >
                  {c.name} <span className="text-muted">{c.email}</span>
                </button>
              ))}
            </div>
          )}
        </Field>
        <Field label="Kópia">
          <Input value={f.cc} onChange={(e) => setF({ ...f, cc: e.target.value })} />
        </Field>
        <Field label="Predmet" className="sm:col-span-2">
          <Input value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} />
        </Field>
        <Field label="Správa" className="sm:col-span-2">
          <Textarea rows={9} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
        </Field>
        <Field label="Prílohy (len názvy, ukážka)" className="sm:col-span-2">
          <Input value={f.attachments} onChange={(e) => setF({ ...f, attachments: e.target.value })} placeholder="ponuka.pdf" />
        </Field>
      </div>
      {draft.ticket_id && <p className="mt-2 text-[13px] text-muted">E-mail sa uloží aj do konverzácie tiketu.</p>}
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={() => send(true)}>Uložiť koncept</Button>
        <Button kind="primary" disabled={!f.to || !f.subject || !f.body} onClick={() => send(false)}>
          Odoslať
        </Button>
      </div>
    </Modal>
  )
}
