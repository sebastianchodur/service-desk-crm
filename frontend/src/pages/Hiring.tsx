import { useState } from 'react'
import { api, refreshAll, useData } from '../api'
import { date, dateTime } from '../format'
import { Button, Empty, Field, Input, Link, Loading, Modal, PageHeader, Panel, Select, Textarea, go, toast } from '../ui'
import { scoreClass } from './Coaching'

type Stage = { key: string; label: string }
type Job = {
  id: number
  title: string
  department: string
  hiring_manager: { id: number; name: string } | null
  location: string
  employment: string
  salary: string
  status: string
  created_at: string
  counts: Record<string, number>
  total: number
}
type JobCrit = {
  key: string
  label: string
  must: boolean
  weight: number
  good: string
  min_years: number
  short: string
}
type CandRow = {
  id: number
  name: string
  blind: string
  stage: string
  score: number
  engine: 'rules' | 'claude'
  missing_musts: string[]
  source: string
  applied_at: string
  updated_at: string
  scorecards: number
  interview_avg: number | null
  recommendations: string[]
}
type JobDetail = Job & {
  description: string
  criteria: JobCrit[]
  candidates: CandRow[]
  stages: Stage[]
}
type Screen = {
  key: string
  label: string
  must: boolean
  weight: number
  level: number
  evidence: string
  comment: string
}
type Kit = {
  key: string
  label: string
  must: boolean
  question: string
  listen_for: string
  check: string | null
}
type Card = {
  id: number
  interviewer: { id: number; name: string }
  ratings: Record<string, number>
  recommendation: string
  notes: string
  created_at: string
}
type CandDetail = CandRow & {
  email: string
  phone: string
  job: { id: number; title: string; criteria: JobCrit[] }
  stage_reason: string | null
  stage_by: string | null
  cv: string
  cv_blind: string
  screening: Screen[]
  summary: string
  kit: Kit[]
  scorecards: Card[]
  scorecard_summary: {
    count: number
    average: number | null
    by_criterion: Record<string, number>
    recommendations: Record<string, number>
    split: boolean
  }
  emails: {
    id: number
    subject: string
    body: string
    created_at: string
    transport: string
  }[]
  history: { at: string; summary: string }[]
  stages: Stage[]
  rating_labels: Record<string, string>
  recommendation_labels: Record<string, string>
}

const ENGINE = { claude: 'Claude', rules: 'pravidlá' }
const LEVEL = ['nenašlo sa', 'čiastočne', 'spĺňa']
const LEVEL_CLASS = ['text-alert', 'text-warn', 'text-ok']
const BLIND_KEY = 'crm.hiring.blind'

function useBlind(): [boolean, (v: boolean) => void] {
  const [blind, set] = useState(() => localStorage.getItem(BLIND_KEY) !== '0')
  return [
    blind,
    (v) => {
      localStorage.setItem(BLIND_KEY, v ? '1' : '0')
      set(v)
    },
  ]
}

function BlindToggle({ blind, setBlind }: { blind: boolean; setBlind: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-[14px]">
      <input type="checkbox" checked={blind} onChange={(e) => setBlind(e.target.checked)} />
      Bez mien (slepé posudzovanie)
    </label>
  )
}

export function Hiring({ route }: { route: string[] }) {
  const [, kind, id] = route
  if (kind === 'job' && id) return <JobView id={Number(id)} />
  if (kind === 'candidate' && id) return <CandidateView id={Number(id)} />
  return <Jobs />
}

function Jobs() {
  const { data } = useData<{ items: Job[]; stages: Stage[]; ai: boolean }>('/hiring/jobs')
  if (!data) return <Loading />
  const active = data.stages.filter((s) => s.key !== 'rejected')
  return (
    <>
      <PageHeader title="Nábor" sub="Otvorené pozície a uchádzači. Program životopisy len porovná s požiadavkami, o každom kroku rozhoduje človek." />
      {data.items.length === 0 ? (
        <Empty>Nábor vidí manažér a administrátor (všetky pozície) a vedúci oddelenia (pozície svojho oddelenia).</Empty>
      ) : (
        <div className="space-y-3">
          {data.items.map((j) => (
            <a key={j.id} href={`#hiring/job/${j.id}`} className="block rounded border border-line bg-panel p-4 hover:bg-hover">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <p className="font-semibold">{j.title}</p>
                <p className="text-[13px] text-muted">
                  {j.department}, {j.location}, otvorená od {date(j.created_at)}
                </p>
              </div>
              <p className="text-[13px] text-muted">
                Rozhoduje {j.hiring_manager?.name ?? '–'} · {j.salary}
              </p>
              <dl className="mt-3 grid grid-cols-3 gap-2 text-[13px] sm:grid-cols-6">
                {active.map((s) => (
                  <div key={s.key} className="rounded border border-line px-2 py-1">
                    <dt className="text-muted">{s.label}</dt>
                    <dd className="num text-lg font-semibold">{j.counts[s.key]}</dd>
                  </div>
                ))}
                <div className="rounded border border-line px-2 py-1">
                  <dt className="text-muted">Zamietnutí</dt>
                  <dd className="num text-lg text-muted">{j.counts.rejected}</dd>
                </div>
              </dl>
            </a>
          ))}
        </div>
      )}
      <HowItWorks ai={data.ai} />
    </>
  )
}

function HowItWorks({ ai }: { ai: boolean }) {
  return (
    <Panel title="Ako funguje triedenie životopisov" className="mt-4">
      <div className="grid gap-4 text-[14px] md:grid-cols-2">
        <div className="space-y-2">
          <p>
            Najprv sa zo životopisu odstráni meno, kontakt, dátum narodenia, adresa a štátna príslušnosť. Potom sa porovná s kritériami pozície: každé dostane „spĺňa“, „čiastočne“ alebo „nenašlo sa“ a
            k tomu citát zo životopisu.
          </p>
          <p>Zhoda 0 až 100 je vážený súčet kritérií. Slúži len na zoradenie, nikoho nevyradí.</p>
        </div>
        <div className="space-y-2">
          <p>Keď chýba povinná požiadavka, uchádzač je označený, ale ostáva v zozname. Zamietnuť môže iba človek a musí napísať dôvod. Uchádzač dostane zdvorilý e-mail.</p>
          <p>
            Umelá inteligencia pri výbere zamestnancov patrí podľa EU AI Act medzi vysoko rizikové použitia, preto človek rozhoduje a každý bod má dôkaz. Porovnáva{' '}
            {ai ? 'Claude, pri chybe pravidlá' : 'sada pravidiel bez AI (Claude sa zapne v .env)'}.
          </p>
        </div>
      </div>
    </Panel>
  )
}

function JobView({ id }: { id: number }) {
  const { data } = useData<JobDetail>(`/hiring/jobs/${id}`)
  const [blind, setBlind] = useBlind()
  const [adding, setAdding] = useState(false)
  if (!data) return <Loading />
  const columns = data.stages
  const short = Object.fromEntries(data.criteria.map((c) => [c.label, c.short]))
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="hiring">Nábor</Link> / pozícia
      </p>
      <PageHeader
        title={data.title}
        sub={`${data.department}, ${data.location}, ${data.employment}, ${data.salary}`}
        actions={
          <Button kind="primary" onClick={() => setAdding(true)}>
            Pridať uchádzača
          </Button>
        }
      />
      <div className="grid gap-4 lg:grid-cols-[2fr_3fr]">
        <Panel title="Popis pozície">
          <p className="text-[14px]">{data.description}</p>
          <p className="mt-2 text-[13px] text-muted">Rozhoduje {data.hiring_manager?.name ?? '–'}</p>
        </Panel>
        <Panel title="Kritériá" pad={false}>
          <table className="w-full text-[14px]">
            <tbody>
              {data.criteria.map((c) => (
                <tr key={c.key} className="border-t border-line align-top first:border-t-0">
                  <td className="px-4 py-1.5">
                    <span className="font-medium">{c.label}</span>
                    {c.must && <span className="ml-2 text-[12px] text-alert">povinné</span>}
                    <p className="text-[13px] text-muted">{c.good}</p>
                  </td>
                  <td className="num whitespace-nowrap px-4 py-1.5 text-right">{c.weight} %</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      </div>
      <div className="mb-2 mt-5 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Uchádzači ({data.candidates.length})</h2>
        <BlindToggle blind={blind} setBlind={setBlind} />
      </div>
      <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
        {columns.map((s) => {
          const items = data.candidates.filter((c) => c.stage === s.key)
          return (
            <section key={s.key} className="min-w-0 rounded border border-line bg-field p-2">
              <h3 className="mb-2 px-1 text-[13px] font-semibold">
                {s.label} <span className="num font-normal text-muted">{items.length}</span>
              </h3>
              <div className="space-y-2">
                {items.map((c) => (
                  <CandCard key={c.id} c={c} blind={blind} short={short} />
                ))}
                {items.length === 0 && <p className="px-1 text-[13px] text-muted">nikto</p>}
              </div>
            </section>
          )
        })}
      </div>
      {adding && <AddCandidate job={data} onClose={() => setAdding(false)} />}
    </>
  )
}

function CandCard({ c, blind, short }: { c: CandRow; blind: boolean; short: Record<string, string> }) {
  return (
    <a href={`#hiring/candidate/${c.id}`} className={`block rounded border border-line bg-panel p-2 hover:bg-hover ${c.stage === 'rejected' ? 'opacity-70' : ''}`}>
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 truncate text-[14px] font-medium">{blind ? c.blind : c.name}</p>
        <p className={`num shrink-0 font-semibold ${scoreClass(c.score)}`} title="Zhoda s požiadavkami">
          {c.score}
        </p>
      </div>
      {c.missing_musts.length > 0 && <p className="mt-1 text-[12px] text-alert">Chýba: {c.missing_musts.map((m) => short[m] ?? m).join(', ')}</p>}
      <p className="mt-1 text-[12px] text-muted">{c.interview_avg !== null ? `Pohovor ${c.interview_avg} / 4, ${c.scorecards} hárky` : `Prihláška ${date(c.applied_at)}`}</p>
    </a>
  )
}

function AddCandidate({ job, onClose }: { job: JobDetail; onClose: () => void }) {
  const [f, setF] = useState({ name: '', email: '', phone: '', cv_text: '' })
  const [busy, setBusy] = useState(false)
  const done = (cid: number, score: number) => {
    toast(`Životopis porovnaný: zhoda ${score}/100. Uchádzač dostal potvrdenie e-mailom.`)
    refreshAll()
    onClose()
    go(`hiring/candidate/${cid}`)
  }
  const submit = async () => {
    setBusy(true)
    try {
      const r = await api<{ id: number; score: number }>(`/hiring/jobs/${job.id}/candidates`, { method: 'POST', body: f })
      done(r.id, r.score)
    } catch (e) {
      toast((e as Error).message, true)
      setBusy(false)
    }
  }
  const demo = async () => {
    setBusy(true)
    try {
      const r = await api<{ id: number; score: number }>(`/hiring/jobs/${job.id}/demo-candidate`, { method: 'POST' })
      done(r.id, r.score)
    } catch (e) {
      toast((e as Error).message, true)
      setBusy(false)
    }
  }
  return (
    <Modal title={`Nový uchádzač: ${job.title}`} onClose={onClose} wide>
      <div className="space-y-3 text-[14px]">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Meno a priezvisko">
            <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </Field>
          <Field label="E-mail">
            <Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          </Field>
          <Field label="Telefón">
            <Input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
          </Field>
        </div>
        <Field label="Životopis (text)">
          <Textarea rows={10} value={f.cv_text} onChange={(e) => setF({ ...f, cv_text: e.target.value })} />
        </Field>
        <div className="flex flex-wrap justify-between gap-2">
          <Button onClick={demo} disabled={busy}>
            Vymyslený uchádzač na ukážku
          </Button>
          <div className="flex gap-2">
            <Button onClick={onClose}>Zrušiť</Button>
            <Button kind="primary" onClick={submit} disabled={busy || f.name.length < 3 || f.cv_text.length < 40}>
              {busy ? 'Porovnáva sa…' : 'Uložiť a porovnať'}
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  )
}

function CandidateView({ id }: { id: number }) {
  const { data } = useData<CandDetail>(`/hiring/candidates/${id}`)
  const [blind, setBlind] = useBlind()
  const [stage, setStage] = useState<string | null>(null)
  const [card, setCard] = useState(false)
  if (!data) return <Loading />
  const label = Object.fromEntries(data.stages.map((s) => [s.key, s.label]))
  const next: Record<string, string[]> = {
    new: ['screened', 'interview', 'rejected'],
    screened: ['interview', 'rejected'],
    interview: ['offer', 'rejected'],
    offer: ['hired', 'rejected'],
    hired: [],
    rejected: ['screened'],
  }
  const canCard = ['interview', 'offer', 'hired'].includes(data.stage)
  const sum = data.scorecard_summary
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="hiring">Nábor</Link> / <Link to={`hiring/job/${data.job.id}`}>{data.job.title}</Link> / uchádzač
      </p>
      <PageHeader
        title={blind ? data.blind : data.name}
        sub={
          <>
            {label[data.stage]} · prihláška {dateTime(data.applied_at)} cez {data.source}
            {!blind && ` · ${data.email}, ${data.phone}`}
          </>
        }
        actions={<BlindToggle blind={blind} setBlind={setBlind} />}
      />
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
        <div className="min-w-0 space-y-4">
          <Panel title="Porovnanie s požiadavkami" actions={<span className="text-[13px] text-muted">{ENGINE[data.engine]}</span>}>
            <p className="leading-none">
              <span className={`num text-4xl font-semibold ${scoreClass(data.score)}`}>{data.score}</span>
              <span className="text-muted"> / 100 zhoda</span>
            </p>
            <p className="mt-2 text-[14px]">{data.summary}</p>
            <div className="mt-3 divide-y divide-line border-t border-line">
              {data.screening.map((c) => (
                <div key={c.key} className="grid gap-1 py-2 text-[14px] sm:grid-cols-[minmax(0,2fr)_auto]">
                  <div className="min-w-0">
                    <p className="font-medium">
                      {c.label}
                      {c.must && <span className="ml-2 text-[12px] font-normal text-alert">povinné</span>}
                    </p>
                    {c.evidence ? <p className="text-[13px] text-muted">„{c.evidence}“</p> : <p className="text-[13px] text-muted">{c.comment}</p>}
                  </div>
                  <p className={`whitespace-nowrap text-[13px] font-semibold sm:text-right ${LEVEL_CLASS[c.level]}`}>{LEVEL[c.level]}</p>
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="Pohovor: rovnaké otázky pre každého">
            <ol className="space-y-3 text-[14px]">
              {data.kit.map((k, i) => (
                <li key={k.key}>
                  <p className="font-medium">
                    {i + 1}. {k.question}
                  </p>
                  <p className="text-[13px] text-muted">
                    {k.label}. Dobrá odpoveď: {k.listen_for}
                  </p>
                  {k.check && <p className="mt-0.5 text-[13px] text-warn">{k.check}</p>}
                </li>
              ))}
            </ol>
          </Panel>
          <Panel title={blind ? 'Životopis bez osobných údajov' : 'Životopis'}>
            <pre className="whitespace-pre-wrap font-sans text-[14px]">{blind ? data.cv_blind : data.cv}</pre>
          </Panel>
        </div>
        <div className="min-w-0 space-y-4">
          <Panel title="Rozhodnutie">
            <p className="text-[14px]">
              Fáza: <b>{label[data.stage]}</b>
              {data.stage_by && <span className="text-muted">, posunul(a) {data.stage_by}</span>}
            </p>
            {data.stage_reason && <p className="mt-1 text-[14px] text-muted">Dôvod: {data.stage_reason}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {next[data.stage].map((s) => (
                <Button key={s} kind={s === 'rejected' ? 'default' : 'primary'} small onClick={() => setStage(s)}>
                  {s === 'rejected' ? 'Zamietnuť' : s === 'screened' && data.stage === 'rejected' ? 'Vrátiť do výberu' : `Posunúť: ${label[s]}`}
                </Button>
              ))}
            </div>
          </Panel>
          <Panel
            title="Hodnotiace hárky"
            actions={
              canCard && (
                <Button small onClick={() => setCard(true)}>
                  Vyplniť hárok
                </Button>
              )
            }
          >
            {sum.count === 0 ? (
              <p className="text-[14px] text-muted">{canCard ? 'Zatiaľ nikto nevyplnil hárok.' : 'Hárok sa vypĺňa po pohovore.'}</p>
            ) : (
              <>
                <p className="text-[14px]">
                  Priemer <b className="num">{sum.average}</b> / 4 z {sum.count} {sum.count === 1 ? 'hárku' : 'hárkov'}.{' '}
                  {Object.entries(sum.recommendations)
                    .filter(([, n]) => n)
                    .map(([k, n]) => `${data.recommendation_labels[k]}: ${n}`)
                    .join(', ')}
                </p>
                {sum.split && <p className="mt-1 text-[13px] text-warn">Hodnotitelia sa nezhodli. Pred rozhodnutím sa porozprávajte.</p>}
                <div className="mt-3 space-y-3">
                  {data.scorecards.map((k) => (
                    <div key={k.id} className="border-t border-line pt-2 text-[14px]">
                      <p>
                        <b>{k.interviewer.name}</b>: {data.recommendation_labels[k.recommendation]}
                        <span className="text-[13px] text-muted"> · {date(k.created_at)}</span>
                      </p>
                      <p className="text-[13px] text-muted">{data.job.criteria.map((c) => `${c.short} ${k.ratings[c.key] ?? '–'}`).join(' · ')}</p>
                      {k.notes && <p className="text-[13px]">{k.notes}</p>}
                    </div>
                  ))}
                </div>
              </>
            )}
          </Panel>
          <Panel title="E-maily uchádzačovi">
            {data.emails.length === 0 ? (
              <p className="text-[14px] text-muted">Žiadne.</p>
            ) : (
              <div className="space-y-2">
                {data.emails.map((e) => (
                  <details key={e.id} className="text-[14px]">
                    <summary className="cursor-pointer">
                      {e.subject} <span className="text-[13px] text-muted">· {dateTime(e.created_at)}</span>
                    </summary>
                    <p className="mt-1 whitespace-pre-wrap text-[13px] text-muted">{e.body}</p>
                  </details>
                ))}
              </div>
            )}
          </Panel>
          <Panel title="História">
            <ul className="space-y-1 text-[13px]">
              {data.history.map((h, i) => (
                <li key={i}>
                  <span className="text-muted">{dateTime(h.at)}</span> {h.summary}
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
      {stage && <StageModal c={data} to={stage} label={label} onClose={() => setStage(null)} />}
      {card && <ScorecardModal c={data} onClose={() => setCard(false)} />}
    </>
  )
}

function StageModal({ c, to, label, onClose }: { c: CandDetail; to: string; label: Record<string, string>; onClose: () => void }) {
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const needsReason = to === 'rejected' || c.stage === 'rejected'
  const what: Record<string, string> = {
    interview: 'Uchádzač dostane e-mailom pozvánku na pohovor a rozhodujúci vedúci úlohu v kalendári.',
    rejected: 'Uchádzač dostane zdvorilý e-mail. Dôvod ostane v histórii, aby sa dal neskôr vysvetliť.',
    hired: 'Rozhodujúci vedúci dostane úlohy na nástup: prístupy, BOZP, mentor, rozhovor po mesiaci.',
  }
  const save = async () => {
    setBusy(true)
    try {
      await api(`/hiring/candidates/${c.id}/stage`, {
        method: 'POST',
        body: { stage: to, reason },
      })
      toast(`Uchádzač je vo fáze ${label[to]}`)
      refreshAll()
      onClose()
    } catch (e) {
      toast((e as Error).message, true)
      setBusy(false)
    }
  }
  return (
    <Modal title={to === 'rejected' ? 'Zamietnuť uchádzača' : `Posunúť do fázy ${label[to]}`} onClose={onClose}>
      <div className="space-y-3 text-[14px]">
        {what[to] && <p>{what[to]}</p>}
        {to === 'rejected' && c.missing_musts.length === 0 && c.score >= 60 && <p className="text-warn">Uchádzač spĺňa všetky povinné požiadavky. Uistite sa, že dôvod sa týka práce.</p>}
        <Field label={needsReason ? 'Dôvod (povinný)' : 'Poznámka (nepovinná)'}>
          <Textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Zrušiť</Button>
          <Button kind="primary" onClick={save} disabled={busy || (needsReason && reason.trim().length < 10)}>
            Potvrdiť
          </Button>
        </div>
      </div>
    </Modal>
  )
}

function ScorecardModal({ c, onClose }: { c: CandDetail; onClose: () => void }) {
  const [ratings, setRatings] = useState<Record<string, string>>(Object.fromEntries(c.job.criteria.map((k) => [k.key, '3'])))
  const [rec, setRec] = useState('yes')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const opts = Object.entries(c.rating_labels).map(([k, v]) => [k, `${k} – ${v}`] as [string, string])
  const save = async () => {
    setBusy(true)
    try {
      await api(`/hiring/candidates/${c.id}/scorecards`, {
        method: 'POST',
        body: {
          ratings: Object.fromEntries(Object.entries(ratings).map(([k, v]) => [k, Number(v)])),
          recommendation: rec,
          notes,
        },
      })
      toast('Hodnotiaci hárok uložený')
      refreshAll()
      onClose()
    } catch (e) {
      toast((e as Error).message, true)
      setBusy(false)
    }
  }
  return (
    <Modal title="Hodnotiaci hárok z pohovoru" onClose={onClose} wide>
      <div className="space-y-3 text-[14px]">
        <p className="text-muted">Hodnoťte každé kritérium podľa odpovedí na pohovore, nie podľa životopisu ani hárkov kolegov.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          {c.job.criteria.map((k) => (
            <Field key={k.key} label={k.label}>
              <Select value={ratings[k.key]} onChange={(v) => setRatings({ ...ratings, [k.key]: v })} options={opts} />
            </Field>
          ))}
        </div>
        <Field label="Odporúčanie">
          <Select value={rec} onChange={setRec} options={Object.entries(c.recommendation_labels)} />
        </Field>
        <Field label="Poznámky (konkrétne príklady z odpovedí)">
          <Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Zrušiť</Button>
          <Button kind="primary" onClick={save} disabled={busy}>
            Uložiť hárok
          </Button>
        </div>
      </div>
    </Modal>
  )
}
