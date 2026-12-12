import { useEffect, useState } from 'react'
import { api, refreshAll, useData, type Template } from '../api'
import { duration } from '../format'
import { PRIORITY, ROLE, TIER } from '../labels'
import { Integrations } from './Integrations'
import { Button, Field, Input, Loading, Modal, PageHeader, Panel, Select, Tabs, Textarea, go, toast, useMeta, useNames } from '../ui'

type Tab = 'sla' | 'routing' | 'templates' | 'users' | 'departments' | 'integrations' | 'data'
type SlaRule = { id: number; tier: string; priority: string; first_response_min: number; resolution_min: number; calendar: '24x7' | 'business' }
type Hours = { opens: string; closes: string; workdays: string; days_of_rest: { date: string; name: string }[] }
type Rule = { id: number; position: number; keyword: string; department_id: number; category: string; priority: string; active: boolean }

export function Settings({ tab }: { tab?: string }) {
  const meta = useMeta()
  const t = (tab as Tab) || 'sla'
  const canManage = meta.me.role === 'manager' || meta.me.role === 'admin'
  return (
    <div>
      <PageHeader title="Nastavenia" sub={canManage ? undefined : `Ako ${ROLE[meta.me.role].toLowerCase()} môžete nastavenia len prezerať, meniť ich môže manažér alebo administrátor.`} />
      <div className="mb-4">
        <Tabs
          value={t}
          onChange={(v) => go(`/settings/${v}`)}
          tabs={[
            ['sla', 'SLA pravidlá'],
            ['routing', 'Smerovanie'],
            ['templates', 'Šablóny'],
            ['users', 'Používatelia'],
            ['departments', 'Oddelenia a tímy'],
            ['integrations', 'Integrácie'],
            ['data', 'Ukážkové dáta'],
          ]}
        />
      </div>
      {t === 'sla' && (
        <div className="grid gap-4">
          <SlaSettings canEdit={canManage} />
          <BusinessHours canEdit={canManage} />
        </div>
      )}
      {t === 'routing' && <Routing canEdit={meta.me.role !== 'agent'} />}
      {t === 'templates' && <Templates />}
      {t === 'integrations' && <Integrations />}
      {t === 'users' && <Users canEdit={meta.me.role === 'admin'} />}
      {t === 'departments' && <Departments />}
      {t === 'data' && <DataReset canEdit={canManage} />}
    </div>
  )
}

function SlaSettings({ canEdit }: { canEdit: boolean }) {
  const { data } = useData<SlaRule[]>('/settings/sla')
  const [rows, setRows] = useState<SlaRule[] | null>(null)
  useEffect(() => setRows(data), [data])
  if (!rows) return <Loading />
  const set = (id: number, k: 'first_response_min' | 'resolution_min' | 'calendar', v: number | string) => setRows(rows.map((r) => (r.id === id ? { ...r, [k]: v } : r)))
  const save = async () => {
    try {
      await api('/settings/sla', { method: 'PUT', body: rows.map(({ id, first_response_min, resolution_min, calendar }) => ({ id, first_response_min, resolution_min, calendar })) })
      toast('SLA uložené, platí pre nové tikety a zmeny priority')
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Panel title="Termíny podľa zmluvy a priority" actions={canEdit && <Button kind="primary" small onClick={save}>Uložiť</Button>} pad={false}>
      <table className="w-full text-left">
        <thead className="text-[13px] text-muted">
          <tr className="border-b border-line">
            <th className="px-4 py-2 font-normal">Zmluva</th>
            <th className="px-2 py-2 font-normal">Priorita</th>
            <th className="px-2 py-2 font-normal">Prvá odpoveď do (min)</th>
            <th className="px-2 py-2 font-normal">Vyriešenie do (min)</th>
            <th className="px-4 py-2 font-normal">Čas beží</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b border-line last:border-0">
              <td className="px-4 py-1.5">{TIER[r.tier]}</td>
              <td className="px-2 py-1.5">{PRIORITY[r.priority]}</td>
              <td className="px-2 py-1.5">
                <Input type="number" disabled={!canEdit} value={r.first_response_min} onChange={(e) => set(r.id, 'first_response_min', Number(e.target.value))} className="w-24" aria-label="Prvá odpoveď v minútach" />
                <span className="ml-2 text-[13px] text-muted">{duration(r.first_response_min)}</span>
              </td>
              <td className="px-2 py-1.5">
                <Input type="number" disabled={!canEdit} value={r.resolution_min} onChange={(e) => set(r.id, 'resolution_min', Number(e.target.value))} className="w-24" aria-label="Vyriešenie v minútach" />
                <span className="ml-2 text-[13px] text-muted">{duration(r.resolution_min)}</span>
              </td>
              <td className="px-4 py-1.5">
                {canEdit ? (
                  <Select value={r.calendar} onChange={(v) => set(r.id, 'calendar', v)} ariaLabel="Kalendár SLA" options={[['24x7', 'nonstop'], ['business', 'v pracovných hodinách']]} />
                ) : (
                  <span>{r.calendar === 'business' ? 'v pracovných hodinách' : 'nonstop'}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="px-4 py-3 text-[13px] text-muted">Pri pracovných hodinách stojí čas v noci, cez víkend a počas dní pracovného pokoja. V stave „čaká na zákazníka“ sa termín vyriešenia posúva o čas čakania.</p>
    </Panel>
  )
}

function BusinessHours({ canEdit }: { canEdit: boolean }) {
  const { data } = useData<Hours>('/settings/hours')
  const [f, setF] = useState<{ opens: string; closes: string } | null>(null)
  useEffect(() => {
    if (data) setF({ opens: data.opens, closes: data.closes })
  }, [data])
  if (!data || !f) return <Loading />
  const save = async () => {
    try {
      await api('/settings/hours', { method: 'PUT', body: f })
      toast(`Pracovné hodiny ${f.opens} až ${f.closes}, platia pre nové termíny`)
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  const fmt = (iso: string) => new Date(iso + 'T12:00:00').toLocaleDateString('sk-SK', { weekday: 'short', day: 'numeric', month: 'numeric', year: 'numeric' })
  return (
    <Panel title="Pracovné hodiny a sviatky" actions={canEdit && <Button kind="primary" small onClick={save}>Uložiť</Button>}>
      <div className="flex flex-wrap items-end gap-4">
        <Field label="Otvárame">
          <Input type="time" disabled={!canEdit} value={f.opens} onChange={(e) => setF({ ...f, opens: e.target.value })} />
        </Field>
        <Field label="Zatvárame">
          <Input type="time" disabled={!canEdit} value={f.closes} onChange={(e) => setF({ ...f, closes: e.target.value })} />
        </Field>
        <p className="pb-2 text-[13px] text-muted">Pracovné dni {data.workdays}. Zmena platí pre termíny vypočítané odteraz.</p>
      </div>
      <h3 className="mt-4 mb-1 text-[13px] font-semibold">Dni pracovného pokoja (zákon 241/1993 Z. z.)</h3>
      <ul className="grid gap-x-6 text-[13px] sm:grid-cols-2 lg:grid-cols-3">
        {data.days_of_rest.map((d) => (
          <li key={d.date} className="flex justify-between gap-3 border-b border-line py-1">
            <span>{d.name}</span>
            <span className="num whitespace-nowrap text-muted">{fmt(d.date)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[13px] text-muted">V roku 2026 nie sú 8. máj a 15. september dňami pracovného pokoja (§ 4b). Sviatky 1. 9., 28. 10. a 17. 11. sú pracovné dni.</p>
    </Panel>
  )
}

function Routing({ canEdit }: { canEdit: boolean }) {
  const meta = useMeta()
  const names = useNames()
  const { data } = useData<Rule[]>('/settings/routing')
  const [f, setF] = useState({ keyword: '', department_id: String(meta.departments[0].id), category: '', priority: 'normal' })
  if (!data) return <Loading />
  const add = async () => {
    await api('/settings/routing', { method: 'POST', body: { ...f, department_id: Number(f.department_id), category: f.category || 'Všeobecné' } })
    toast(`Pravidlo „${f.keyword}“ pridané`)
    setF({ ...f, keyword: '', category: '' })
    refreshAll()
  }
  const toggle = async (r: Rule) => {
    await api(`/settings/routing/${r.id}`, { method: 'PUT', body: { ...r, active: !r.active } })
    refreshAll()
  }
  return (
    <Panel title="Smerovanie prichádzajúcich e-mailov" pad={false}>
      <p className="px-4 py-3 text-muted">
        Keď predmet alebo text e-mailu obsahuje kľúčové slovo, vznikne tiket v danom oddelení. Platí prvé pravidlo zhora. Vyskúšať sa to dá tlačidlom „Simulovať prijatý e-mail“ v E-mailoch.
      </p>
      <table className="w-full border-t border-line text-left">
        <thead className="text-[13px] text-muted">
          <tr className="border-b border-line">
            <th className="px-4 py-2 font-normal">Poradie</th>
            <th className="px-2 py-2 font-normal">Obsahuje</th>
            <th className="px-2 py-2 font-normal">Oddelenie</th>
            <th className="hidden px-2 py-2 font-normal sm:table-cell">Kategória</th>
            <th className="hidden px-2 py-2 font-normal sm:table-cell">Priorita</th>
            <th className="px-4 py-2 font-normal">Aktívne</th>
          </tr>
        </thead>
        <tbody>
          {data.map((r) => (
            <tr key={r.id} className={`border-b border-line ${r.active ? '' : 'text-muted'}`}>
              <td className="num px-4 py-2">{r.position}</td>
              <td className="px-2 py-2 font-mono text-[13px]">{r.keyword}</td>
              <td className="px-2 py-2">{names.dept(r.department_id)}</td>
              <td className="hidden px-2 py-2 sm:table-cell">{r.category}</td>
              <td className="hidden px-2 py-2 sm:table-cell">{PRIORITY[r.priority]}</td>
              <td className="px-4 py-2">
                <input type="checkbox" checked={r.active} disabled={!canEdit} onChange={() => toggle(r)} aria-label={`Pravidlo ${r.keyword} aktívne`} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {canEdit && (
        <div className="flex flex-wrap items-end gap-2 p-4">
          <Field label="Kľúčové slovo">
            <Input value={f.keyword} onChange={(e) => setF({ ...f, keyword: e.target.value })} placeholder="napr. umývačk" />
          </Field>
          <Field label="Oddelenie">
            <Select value={f.department_id} onChange={(v) => setF({ ...f, department_id: v })} options={meta.departments.map((d) => [d.id, d.name])} />
          </Field>
          <Field label="Kategória">
            <Input value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} />
          </Field>
          <Field label="Priorita">
            <Select value={f.priority} onChange={(v) => setF({ ...f, priority: v })} options={Object.entries(PRIORITY)} />
          </Field>
          <Button kind="primary" disabled={f.keyword.length < 2} onClick={add}>
            Pridať pravidlo
          </Button>
        </div>
      )}
    </Panel>
  )
}

function Templates() {
  const names = useNames()
  const { data } = useData<Template[]>('/templates')
  const [edit, setEdit] = useState<Template | 'new' | null>(null)
  if (!data) return <Loading />
  const CH: Record<string, string> = { reply: 'Odpoveď v tikete', email: 'E-mail', sms: 'SMS' }
  return (
    <Panel title="Šablóny správ" actions={<Button kind="primary" small onClick={() => setEdit('new')}>Nová šablóna</Button>} pad={false}>
      <table className="w-full text-left">
        <thead className="text-[13px] text-muted">
          <tr className="border-b border-line">
            <th className="px-4 py-2 font-normal">Názov</th>
            <th className="px-2 py-2 font-normal">Kanál</th>
            <th className="hidden px-2 py-2 font-normal md:table-cell">Oddelenie</th>
            <th className="px-4 py-2 text-right font-normal">Použitá</th>
          </tr>
        </thead>
        <tbody>
          {data.map((t) => (
            <tr key={t.id} className="cursor-pointer border-b border-line last:border-0 hover:bg-hover" onClick={() => setEdit(t)}>
              <td className="w-full max-w-0 px-4 py-2">
                {t.name}
                <div className="truncate text-[13px] text-muted">{t.body}</div>
              </td>
              <td className="px-2 py-2">{CH[t.channel]}</td>
              <td className="hidden px-2 py-2 md:table-cell">{t.department_id ? names.dept(t.department_id) : 'Všetky'}</td>
              <td className="num px-4 py-2 text-right">{t.uses}×</td>
            </tr>
          ))}
        </tbody>
      </table>
      {edit && <TemplateEditor t={edit === 'new' ? null : edit} onClose={() => setEdit(null)} />}
    </Panel>
  )
}

function TemplateEditor({ t, onClose }: { t: Template | null; onClose: () => void }) {
  const meta = useMeta()
  const [f, setF] = useState({ channel: t?.channel ?? 'reply', name: t?.name ?? '', subject: t?.subject ?? '', body: t?.body ?? '', department_id: t?.department_id ? String(t.department_id) : '' })
  const save = async () => {
    try {
      await api(t ? `/templates/${t.id}` : '/templates', { method: t ? 'PUT' : 'POST', body: { ...f, department_id: f.department_id ? Number(f.department_id) : null } })
      toast('Šablóna uložená')
      onClose()
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  const remove = async () => {
    if (!t || !window.confirm(`Zmazať šablónu „${t.name}“?`)) return
    await api(`/templates/${t.id}`, { method: 'DELETE' })
    toast('Šablóna zmazaná')
    onClose()
    refreshAll()
  }
  return (
    <Modal title={t ? 'Upraviť šablónu' : 'Nová šablóna'} onClose={onClose} wide>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Názov">
          <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        </Field>
        <Field label="Kanál">
          <Select value={f.channel} onChange={(v) => setF({ ...f, channel: v })} options={[['reply', 'Odpoveď v tikete'], ['email', 'E-mail'], ['sms', 'SMS']]} />
        </Field>
        <Field label="Oddelenie">
          <Select value={f.department_id} onChange={(v) => setF({ ...f, department_id: v })} placeholder="Všetky" options={meta.departments.map((d) => [d.id, d.name])} />
        </Field>
        {f.channel === 'email' && (
          <Field label="Predmet" className="sm:col-span-3">
            <Input value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} />
          </Field>
        )}
        <Field label="Text" className="sm:col-span-3">
          <Textarea rows={8} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
        </Field>
      </div>
      <p className="mt-2 text-[13px] text-muted">
        Premenné {'{{contact.first_name}}'}, {'{{contact.name}}'}, {'{{company.name}}'}, {'{{ticket.number}}'}, {'{{ticket.subject}}'}, {'{{agent.name}}'}, {'{{org.name}}'}, {'{{date}}'}
      </p>
      <div className="mt-4 flex justify-between gap-2">
        {t ? (
          <Button kind="danger" onClick={remove}>
            Zmazať
          </Button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button onClick={onClose}>Zrušiť</Button>
          <Button kind="primary" disabled={f.name.length < 2 || f.body.length < 2} onClick={save}>
            Uložiť
          </Button>
        </div>
      </div>
    </Modal>
  )
}

function Users({ canEdit }: { canEdit: boolean }) {
  const meta = useMeta()
  const names = useNames()
  const [dept, setDept] = useState('')
  const patch = async (id: number, body: Record<string, unknown>) => {
    try {
      await api(`/agents/${id}`, { method: 'PATCH', body })
      toast('Používateľ upravený')
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  const rows = meta.agents.filter((a) => !dept || String(a.department_id) === dept)
  return (
    <Panel
      title={`Používatelia ${rows.length}`}
      actions={<Select ariaLabel="Oddelenie" value={dept} onChange={setDept} placeholder="Všetky oddelenia" options={meta.departments.map((d) => [d.id, d.name])} />}
      pad={false}
    >
      <table className="w-full text-left">
        <thead className="text-[13px] text-muted">
          <tr className="border-b border-line">
            <th className="px-4 py-2 font-normal">Meno</th>
            <th className="hidden px-2 py-2 font-normal md:table-cell">Tím</th>
            <th className="px-2 py-2 font-normal">Rola</th>
            <th className="hidden px-2 py-2 font-normal sm:table-cell">Dostupnosť</th>
            <th className="px-4 py-2 font-normal">Aktívny</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.id} className={`border-b border-line last:border-0 ${a.active ? '' : 'text-muted'}`}>
              <td className="px-4 py-2">
                {a.name}
                <div className="text-[13px] text-muted">{a.email}</div>
              </td>
              <td className="hidden px-2 py-2 md:table-cell">
                {names.dept(a.department_id)}
                <div className="text-[13px] text-muted">{names.team(a.team_id)}</div>
              </td>
              <td className="px-2 py-2">
                {canEdit ? <Select ariaLabel={`Rola ${a.name}`} value={a.role} onChange={(v) => patch(a.id, { role: v })} options={Object.entries(ROLE)} /> : ROLE[a.role]}
              </td>
              <td className="hidden px-2 py-2 sm:table-cell">{a.status === 'online' ? 'Pripojený' : a.status === 'away' ? 'Preč' : 'Odpojený'}</td>
              <td className="px-4 py-2">
                <input type="checkbox" checked={a.active} disabled={!canEdit} onChange={() => patch(a.id, { active: !a.active })} aria-label={`${a.name} aktívny`} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!canEdit && <p className="px-4 py-3 text-[13px] text-muted">Role a aktivitu môže meniť len administrátor.</p>}
    </Panel>
  )
}

function Departments() {
  const meta = useMeta()
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {meta.departments.map((d) => {
        const people = meta.agents.filter((a) => a.department_id === d.id)
        return (
          <Panel key={d.id} title={d.name}>
            <p className="text-muted">{d.description}</p>
            <p className="mt-2 text-[13px]">
              {d.mailbox}, <span className="num">{d.phone}</span>
            </p>
            <ul className="mt-3 divide-y divide-line border-t border-line">
              {d.teams.map((t) => (
                <li key={t.id} className="py-2">
                  <span className="font-semibold">{t.name}</span>
                  <div className="text-[13px] text-muted">
                    {people
                      .filter((a) => a.team_id === t.id)
                      .map((a) => `${a.name}${a.role !== 'agent' ? ` (${ROLE[a.role].toLowerCase()})` : ''}`)
                      .join(', ')}
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[13px] text-muted">Kategórie tiketov {d.categories.join(', ')}</p>
          </Panel>
        )
      })}
    </div>
  )
}

function DataReset({ canEdit }: { canEdit: boolean }) {
  const [busy, setBusy] = useState(false)
  const reset = async () => {
    if (!window.confirm('Zmazať všetky zmeny a vygenerovať ukážkové dáta znova?')) return
    setBusy(true)
    try {
      const r = await api<{ tickets: number }>('/admin/reset', { method: 'POST' })
      toast(`Dáta obnovené, ${r.tickets} tiketov`)
      refreshAll()
      go('/dashboard')
    } catch (e) {
      toast((e as Error).message, true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Panel title="Ukážkové dáta">
      <p className="max-w-2xl text-muted">
        Všetky firmy, ľudia, tikety a správy sú vymyslené a generujú sa z pevného seedu. Rovnaký seed dá vždy rovnaké dáta, časy sa posunú k dnešnému dňu. Reset zmaže všetko, čo ste v ukážke vytvorili.
      </p>
      <Button kind="danger" className="mt-3" disabled={!canEdit || busy} onClick={reset}>
        {busy ? 'Generujem…' : 'Obnoviť ukážkové dáta'}
      </Button>
      {!canEdit && <p className="mt-2 text-[13px] text-muted">Reset môže spustiť manažér alebo administrátor.</p>}
    </Panel>
  )
}
