import { useState, useSyncExternalStore } from 'react'
import { api, refreshAll, useData, type TicketRow } from '../api'
import { CHANNEL, PRIORITY } from '../labels'
import { Button, Field, Input, Modal, Select, Textarea, go, toast, useMeta } from '../ui'

type Prefill = { company_id?: number; contact_id?: number; department_id?: number; subject?: string; body?: string; channel?: string }

let current: Prefill | null = null
const subs = new Set<() => void>()
export function openNewTicket(p: Prefill) {
  current = p
  subs.forEach((s) => s())
}
function close() {
  current = null
  subs.forEach((s) => s())
}

export function NewTicketHost() {
  const p = useSyncExternalStore(
    (l) => {
      subs.add(l)
      return () => subs.delete(l)
    },
    () => current,
  )
  return p ? <NewTicket prefill={p} /> : null
}

type CompanyOpt = { id: number; name: string }
type ContactOpt = { id: number; name: string; email: string; phone: string; position: string }

function NewTicket({ prefill }: { prefill: Prefill }) {
  const meta = useMeta()
  const [f, setF] = useState({
    subject: prefill.subject ?? '',
    body: prefill.body ?? '',
    company_id: prefill.company_id ? String(prefill.company_id) : '',
    contact_id: prefill.contact_id ? String(prefill.contact_id) : '',
    department_id: String(prefill.department_id ?? meta.me.department_id),
    team_id: '',
    assignee_id: '',
    priority: 'normal',
    category: '',
    channel: prefill.channel ?? 'phone',
    tags: '',
    attachments: '',
    notify_email: true,
    notify_sms: false,
  })
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof f, v: string | boolean) => setF((x) => ({ ...x, [k]: v }))
  const { data: companies } = useData<{ items: CompanyOpt[] }>('/companies', { page_size: 500 })
  const { data: contacts } = useData<{ items: ContactOpt[] }>(f.company_id ? '/contacts' : null, { company_id: f.company_id, page_size: 50 })
  const dept = meta.departments.find((d) => String(d.id) === f.department_id)
  const agents = meta.agents.filter((a) => String(a.department_id) === f.department_id && a.active)

  const submit = async () => {
    if (f.subject.trim().length < 3 || f.body.trim().length < 3) return toast('Vyplňte predmet aj popis', true)
    setBusy(true)
    try {
      const t = await api<TicketRow>('/tickets', {
        method: 'POST',
        body: {
          subject: f.subject,
          body: f.body,
          company_id: f.company_id ? Number(f.company_id) : null,
          contact_id: f.contact_id ? Number(f.contact_id) : null,
          department_id: Number(f.department_id),
          team_id: f.team_id ? Number(f.team_id) : null,
          assignee_id: f.assignee_id ? Number(f.assignee_id) : null,
          priority: f.priority,
          category: f.category || dept?.categories[0] || 'Všeobecné',
          channel: f.channel,
          tags: f.tags.split(',').map((t) => t.trim()).filter(Boolean),
          attachments: f.attachments.split(',').map((t) => t.trim()).filter(Boolean),
          notify_email: f.notify_email && !!f.contact_id,
          notify_sms: f.notify_sms && !!f.contact_id,
        },
      })
      toast(`Tiket ${t.number} vytvorený${t.assignee ? `, rieši ${t.assignee.name}` : ''}`)
      close()
      refreshAll()
      go(`/tickets/${t.id}`)
    } catch (e) {
      toast((e as Error).message, true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title="Nový tiket" onClose={close} wide>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Firma">
          <Select
            value={f.company_id}
            onChange={(v) => setF((x) => ({ ...x, company_id: v, contact_id: '' }))}
            placeholder="Bez firmy"
            options={(companies?.items ?? []).map((c) => [c.id, c.name])}
          />
        </Field>
        <Field label="Kontaktná osoba">
          <Select
            value={f.contact_id}
            onChange={(v) => set('contact_id', v)}
            placeholder={f.company_id ? 'Vyberte kontakt' : 'Najprv vyberte firmu'}
            options={(contacts?.items ?? []).map((c) => [c.id, `${c.name}, ${c.position}`])}
          />
        </Field>
        <Field label="Predmet" className="sm:col-span-2">
          <Input value={f.subject} onChange={(e) => set('subject', e.target.value)} placeholder="Napr. Chladiaci box nechladí" />
        </Field>
        <Field label="Popis od zákazníka" className="sm:col-span-2">
          <Textarea rows={4} value={f.body} onChange={(e) => set('body', e.target.value)} />
        </Field>
        <Field label="Oddelenie">
          <Select
            value={f.department_id}
            onChange={(v) => setF((x) => ({ ...x, department_id: v, team_id: '', assignee_id: '', category: '' }))}
            options={meta.departments.map((d) => [d.id, d.name])}
          />
        </Field>
        <Field label="Tím">
          <Select value={f.team_id} onChange={(v) => set('team_id', v)} placeholder="Ľubovoľný" options={(dept?.teams ?? []).map((t) => [t.id, t.name])} />
        </Field>
        <Field label="Riešiteľ">
          <Select
            value={f.assignee_id}
            onChange={(v) => set('assignee_id', v)}
            placeholder="Prideliť automaticky (najmenej vyťažený)"
            options={agents.map((a) => [a.id, a.name])}
          />
        </Field>
        <Field label="Kategória">
          <Select value={f.category} onChange={(v) => set('category', v)} placeholder="Vyberte" options={(dept?.categories ?? []).map((c) => [c, c])} />
        </Field>
        <Field label="Priorita">
          <Select value={f.priority} onChange={(v) => set('priority', v)} options={Object.entries(PRIORITY)} />
        </Field>
        <Field label="Kanál">
          <Select value={f.channel} onChange={(v) => set('channel', v)} options={Object.entries(CHANNEL)} />
        </Field>
        <Field label="Štítky (oddeľte čiarkou)">
          <Input value={f.tags} onChange={(e) => set('tags', e.target.value)} placeholder="výjazd, kávovar" />
        </Field>
        <Field label="Prílohy (názvy súborov, len ukážka)">
          <Input value={f.attachments} onChange={(e) => set('attachments', e.target.value)} placeholder="foto_stitku.jpg" />
        </Field>
        <div className="flex flex-col gap-2 sm:col-span-2">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={f.notify_email} onChange={(e) => set('notify_email', e.target.checked)} />
            Poslať zákazníkovi potvrdenie e-mailom
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={f.notify_sms} onChange={(e) => set('notify_sms', e.target.checked)} />
            Poslať potvrdenie SMS správou
          </label>
        </div>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={close}>Zrušiť</Button>
        <Button kind="primary" onClick={submit} disabled={busy}>
          Vytvoriť tiket
        </Button>
      </div>
    </Modal>
  )
}
