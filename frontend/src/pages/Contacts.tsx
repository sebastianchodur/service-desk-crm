import { useState } from 'react'
import { api, refreshAll, useData, type CompanyRef, type TimelineEvent } from '../api'
import { Button, Empty, Input, Link, Loading, PageHeader, Pager, Select, go, toast } from '../ui'
import { openDialer } from './Calls'
import { Timeline } from './Companies'
import { Composer as EmailComposer } from './Inbox'
import { openNewTicket } from './NewTicket'
import { openSms } from './Sms'

type ContactRow = {
  id: number
  company_id: number
  name: string
  position: string
  email: string
  phone: string
  preferred_channel: string
  is_primary: boolean
  sms_opt_in: boolean
  tags: string[]
  company: CompanyRef | null
  open_tickets: number
}
const CH: Record<string, string> = { email: 'E-mail', phone: 'Telefón', sms: 'SMS' }

export function Contacts({ contactId }: { contactId: number | null }) {
  const [f, setF] = useState({ q: '', channel: '', sms_opt_in: '' })
  const [page, setPage] = useState(1)
  const { data } = useData<{ items: ContactRow[]; total: number }>('/contacts', { ...f, page })
  if (contactId) return <ContactDetail id={contactId} />
  return (
    <div>
      <PageHeader title="Kontakty" sub="Ľudia u zákazníkov, s ktorými komunikujeme" />
      <div className="rounded border border-line bg-panel">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <Input value={f.q} onChange={(e) => (setF({ ...f, q: e.target.value }), setPage(1))} placeholder="Meno, e-mail, telefón, pozícia" className="w-full sm:w-64" aria-label="Hľadať kontakt" />
          <Select ariaLabel="Preferovaný kanál" value={f.channel} onChange={(v) => (setF({ ...f, channel: v }), setPage(1))} placeholder="Každý kanál" options={Object.entries(CH)} />
          <Select
            ariaLabel="Súhlas so SMS"
            value={f.sms_opt_in}
            onChange={(v) => (setF({ ...f, sms_opt_in: v }), setPage(1))}
            placeholder="Súhlas so SMS áno aj nie"
            options={[
              ['true', 'Súhlasí so SMS'],
              ['false', 'Nesúhlasí so SMS'],
            ]}
          />
        </div>
        {!data ? (
          <Loading />
        ) : data.items.length === 0 ? (
          <Empty>Nič sa nenašlo.</Empty>
        ) : (
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Meno</th>
                <th className="hidden px-2 py-2 font-normal md:table-cell">Firma</th>
                <th className="hidden px-2 py-2 font-normal lg:table-cell">E-mail a telefón</th>
                <th className="hidden px-2 py-2 font-normal sm:table-cell">Preferuje</th>
                <th className="px-4 py-2 text-right font-normal">Otvorené tikety</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} className="cursor-pointer border-b border-line last:border-0 hover:bg-hover" onClick={() => go(`/contacts/${c.id}`)}>
                  <td className="px-4 py-2.5">
                    <div className="font-semibold">{c.name}</div>
                    <div className="text-[13px] text-muted">
                      {c.position}
                      <span className="md:hidden">, {c.company?.name}</span>
                    </div>
                  </td>
                  <td className="hidden px-2 py-2.5 md:table-cell">{c.company?.name}</td>
                  <td className="hidden px-2 py-2.5 text-[13px] lg:table-cell">
                    {c.email}
                    <div className="num text-muted">{c.phone}</div>
                  </td>
                  <td className="hidden px-2 py-2.5 sm:table-cell">
                    {CH[c.preferred_channel]}
                    {!c.sms_opt_in && <div className="text-[13px] text-muted">bez súhlasu so SMS</div>}
                  </td>
                  <td className="num px-4 py-2.5 text-right">{c.open_tickets}</td>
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

type ContactFull = Omit<ContactRow, 'open_tickets'> & { timeline: TimelineEvent[] }

function ContactDetail({ id }: { id: number }) {
  const { data: c } = useData<ContactFull>(`/contacts/${id}`)
  const [mail, setMail] = useState(false)
  if (!c || c.id !== id) return <Loading />
  const toggleSms = async () => {
    await api(`/contacts/${c.id}`, { method: 'PATCH', body: { sms_opt_in: !c.sms_opt_in } })
    toast(c.sms_opt_in ? 'Súhlas so SMS odvolaný' : 'Súhlas so SMS zaznamenaný')
    refreshAll()
  }
  return (
    <div>
      <div className="mb-1 text-muted">
        <Link to="/contacts">Kontakty</Link> / {c.name}
      </div>
      <PageHeader
        title={c.name}
        sub={
          <>
            {c.position}, <Link to={`/companies/${c.company_id}`}>{c.company?.name}</Link>. {c.email}, <span className="num">{c.phone}</span>. Preferuje {CH[c.preferred_channel].toLowerCase()}.
          </>
        }
        actions={
          <>
            <Button onClick={() => openDialer({ phone: c.phone, contactId: c.id, contactName: c.name })}>Zavolať</Button>
            <Button onClick={() => setMail(true)}>E-mail</Button>
            <Button onClick={() => openSms({ contactId: c.id, name: c.name })}>SMS</Button>
            <Button kind="primary" onClick={() => openNewTicket({ company_id: c.company_id, contact_id: c.id })}>
              Nový tiket
            </Button>
          </>
        }
      />
      <p className="-mt-2 mb-4 text-[13px] text-muted">
        {c.sms_opt_in ? 'Súhlasí so zasielaním SMS.' : 'Nesúhlasí so zasielaním SMS, brána mu správu nepošle.'}{' '}
        <button type="button" className="underline hover:text-ink" onClick={toggleSms}>
          {c.sms_opt_in ? 'Odvolať súhlas' : 'Zaznamenať súhlas'}
        </button>
      </p>
      <section className="rounded border border-line bg-panel">
        <header className="border-b border-line px-4 py-2.5 font-semibold">Časová os</header>
        <Timeline events={c.timeline} />
      </section>
      {mail && <EmailComposer draft={{ to: c.email, contact_id: c.id }} onClose={() => setMail(false)} />}
    </div>
  )
}
