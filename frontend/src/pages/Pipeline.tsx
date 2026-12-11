import { useState } from 'react'
import { api, refreshAll, useData, type CompanyRef, type ContactRef, type Ref } from '../api'
import { date, money } from '../format'
import { STAGE } from '../labels'
import { Button, Field, Input, Link, Loading, Modal, PageHeader, Select, toast, useMeta } from '../ui'

type Deal = {
  id: number
  title: string
  company: CompanyRef | null
  contact: ContactRef | null
  owner: Ref | null
  stage: string
  value: number
  probability: number
  source: string
  expected_close: string
  lost_reason: string | null
  updated_at: string
}
type Res = { items: Deal[]; stages: string[]; totals: Record<string, { count: number; value: number; weighted: number }> }
const SOURCES = ['odporúčanie', 'web', 'veľtrh', 'telefonát', 'existujúci zákazník', 'kampaň']

export function Pipeline() {
  const meta = useMeta()
  const [f, setF] = useState({ owner_id: '', source: '', min_value: '', closing: '', q: '' })
  const [drag, setDrag] = useState<number | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const { data } = useData<Res>('/deals', f)
  const sales = meta.agents.filter((a) => meta.departments.find((d) => d.id === a.department_id)?.code === 'SALES')
  const now = new Date(meta.now)

  const move = async (d: Deal, stage: string) => {
    if (stage === d.stage) return
    let lost_reason: string | null = null
    if (stage === 'lost') {
      lost_reason = window.prompt('Prečo sme obchod prehrali?', 'cena')
      if (lost_reason === null) return
    }
    await api(`/deals/${d.id}`, { method: 'PATCH', body: { stage, lost_reason } })
    toast(`${d.title} presunutý do fázy ${STAGE[stage].toLowerCase()}`)
    refreshAll()
  }
  const open = data ? data.stages.filter((s) => s !== 'won' && s !== 'lost') : []
  const pipeTotal = open.reduce((a, s) => a + (data?.totals[s].value ?? 0), 0)
  const weighted = open.reduce((a, s) => a + (data?.totals[s].weighted ?? 0), 0)

  return (
    <div>
      <PageHeader
        title="Obchod"
        sub={data ? `Otvorené obchody za ${money(pipeTotal)}, vážená hodnota podľa pravdepodobnosti ${money(weighted)}` : ' '}
        actions={
          <Button kind="primary" onClick={() => setAdding(true)}>
            Nový obchod
          </Button>
        }
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Input value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} placeholder="Hľadať obchod" className="w-full sm:w-52" aria-label="Hľadať obchod" />
        <Select ariaLabel="Obchodník" value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} placeholder="Všetci obchodníci" options={[['me', 'Moje'], ...sales.map((a) => [String(a.id), a.name] as [string, string])]} />
        <Select ariaLabel="Zdroj" value={f.source} onChange={(v) => setF({ ...f, source: v })} placeholder="Každý zdroj" options={SOURCES.map((s) => [s, s])} />
        <Select
          ariaLabel="Hodnota"
          value={f.min_value}
          onChange={(v) => setF({ ...f, min_value: v })}
          placeholder="Akákoľvek hodnota"
          options={[
            ['5000', 'Od 5 000 €'],
            ['10000', 'Od 10 000 €'],
            ['20000', 'Od 20 000 €'],
          ]}
        />
        <Select
          ariaLabel="Termín uzavretia"
          value={f.closing}
          onChange={(v) => setF({ ...f, closing: v })}
          placeholder="Akýkoľvek termín"
          options={[
            ['month', 'Uzavretie do 30 dní'],
            ['overdue', 'Po plánovanom termíne'],
          ]}
        />
      </div>
      {!data ? (
        <Loading />
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-3">
          {data.stages.map((s) => {
            const items = data.items.filter((d) => d.stage === s)
            const t = data.totals[s]
            return (
              <div
                key={s}
                className={`flex w-64 shrink-0 flex-col rounded border bg-[#efefec] ${over === s ? 'border-ink' : 'border-line'}`}
                onDragOver={(e) => {
                  e.preventDefault()
                  setOver(s)
                }}
                onDragLeave={() => setOver(null)}
                onDrop={() => {
                  const d = data.items.find((x) => x.id === drag)
                  setOver(null)
                  if (d) move(d, s)
                }}
              >
                <div className="border-b border-line px-3 py-2">
                  <div className="flex justify-between font-semibold">
                    {STAGE[s]} <span className="num text-muted">{t.count}</span>
                  </div>
                  <div className="num text-[13px] text-muted">
                    {money(t.value)}
                    {s !== 'won' && s !== 'lost' && `, vážene ${money(t.weighted)}`}
                  </div>
                </div>
                <div className="flex max-h-[calc(100vh-280px)] min-h-24 flex-col gap-2 overflow-auto p-2">
                  {items.map((d) => {
                    const late = s !== 'won' && s !== 'lost' && new Date(d.expected_close) < now
                    return (
                      <article
                        key={d.id}
                        draggable
                        onDragStart={() => setDrag(d.id)}
                        onDragEnd={() => setDrag(null)}
                        className={`cursor-grab rounded border border-line bg-panel p-2.5 ${drag === d.id ? 'opacity-50' : ''}`}
                      >
                        <div className="font-semibold leading-snug">{d.title}</div>
                        <div className="mt-0.5 truncate text-[13px] text-muted">{d.company && <Link to={`/companies/${d.company.id}`}>{d.company.name}</Link>}</div>
                        <div className="mt-1.5 flex items-baseline justify-between text-[13px]">
                          <span className="num font-semibold">{money(d.value)}</span>
                          <span className={late ? 'font-semibold text-alert' : 'text-muted'}>{s === 'lost' ? d.lost_reason : date(d.expected_close)}</span>
                        </div>
                        <div className="mt-1 flex items-center justify-between gap-2 text-[12px] text-muted">
                          <span className="truncate">
                            {d.owner?.name}, {d.source}
                          </span>
                          <select aria-label="Presunúť do fázy" value={d.stage} onChange={(e) => move(d, e.target.value)} className="rounded border border-line bg-panel px-1 text-[12px]">
                            {data.stages.map((x) => (
                              <option key={x} value={x}>
                                {STAGE[x]}
                              </option>
                            ))}
                          </select>
                        </div>
                      </article>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      )}
      {adding && <NewDeal onClose={() => setAdding(false)} />}
    </div>
  )
}

function NewDeal({ onClose }: { onClose: () => void }) {
  const meta = useMeta()
  const { data: companies } = useData<{ items: { id: number; name: string }[] }>('/companies', { page_size: 500 })
  const [f, setF] = useState({ title: '', company_id: '', value: '5000', stage: 'lead', source: 'telefonát', expected_close: '' })
  const save = async () => {
    try {
      await api('/deals', {
        method: 'POST',
        body: { ...f, company_id: Number(f.company_id), value: Number(f.value), owner_id: meta.me.id, expected_close: f.expected_close || null },
      })
      toast(`Obchod ${f.title} založený`)
      onClose()
      refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title="Nový obchod" onClose={onClose}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Názov" className="sm:col-span-2">
          <Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="Napr. Kávovary pre novú prevádzku" />
        </Field>
        <Field label="Firma" className="sm:col-span-2">
          <Select value={f.company_id} onChange={(v) => setF({ ...f, company_id: v })} placeholder="Vyberte firmu" options={(companies?.items ?? []).map((c) => [c.id, c.name])} />
        </Field>
        <Field label="Hodnota v €">
          <Input type="number" value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} />
        </Field>
        <Field label="Fáza">
          <Select value={f.stage} onChange={(v) => setF({ ...f, stage: v })} options={Object.entries(STAGE).filter(([k]) => k !== 'won' && k !== 'lost')} />
        </Field>
        <Field label="Zdroj">
          <Select value={f.source} onChange={(v) => setF({ ...f, source: v })} options={SOURCES.map((s) => [s, s])} />
        </Field>
        <Field label="Plánované uzavretie">
          <Input type="date" value={f.expected_close} onChange={(e) => setF({ ...f, expected_close: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Zrušiť</Button>
        <Button kind="primary" disabled={f.title.length < 3 || !f.company_id} onClick={save}>
          Založiť
        </Button>
      </div>
    </Modal>
  )
}
