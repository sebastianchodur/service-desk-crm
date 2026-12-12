import { useState } from 'react'
import { api, refreshAll, useData } from '../api'
import { dateTime, money, seconds } from '../format'
import { STATUS } from '../labels'
import { Button, Empty, Field, Link, Loading, Modal, PageHeader, Panel, Select, go, toast, useMeta } from '../ui'

type Rep = {
  id: number
  name: string
  role: string
  score: number | null
  quality: number | null
  results: number
  reviews_90d: number
  reviews_total: number
  won: number
  lost: number
  raw_win_rate: number | null
  trend: number[]
  last_review_at: string | null
  open_deals: number
  won_value: number
  criteria_avg: Record<string, number>
  best: string | null
  weakest: string | null
}
type ReviewRow = {
  id: number
  created_at: string
  score: number
  engine: 'rules' | 'claude'
  scenario: string
  company: { id: number; name: string } | null
  ticket: { id: number; number: string; status: string } | null
  summary: string
  manager_note: string | null
}
type Profile = Rep & { lead: boolean; strengths: [string, number][]; improvements: [string, number][]; reviews: ReviewRow[] }
type Crit = { key: string; label: string; weight: number; score: number | null; evidence: string; comment: string }
type ReviewDetail = ReviewRow & {
  rep: { id: number; name: string }
  criteria: Crit[]
  strengths: string[]
  improvements: string[]
  call: { id: number; phone: string; started_at: string; duration_s: number; contact: string | null }
  transcript: [string, string][]
}
type Rubric = {
  criteria: { key: string; label: string; weight: number; good: string; tip: string }[]
  quality_share: number
  prior_deals: number
  coach_below: number
  window_days: number
  ai: boolean
}

const ENGINE = { claude: 'Claude', rules: 'pravidlá bez AI' }

export function scoreClass(v: number | null): string {
  if (v === null) return 'text-muted'
  return v >= 75 ? 'text-ok' : v >= 55 ? '' : 'text-alert'
}

export function Coaching({ route }: { route: string[] }) {
  const [, kind, id] = route
  if (kind === 'rep' && id) return <RepProfile id={Number(id)} />
  if (kind === 'review' && id) return <Review id={Number(id)} />
  return <Overview />
}

function Overview() {
  const { data } = useData<{ items: Rep[]; lead: boolean; team_win_rate: number; me_is_sales: boolean }>('/coaching/reps')
  const [sim, setSim] = useState(false)
  if (!data) return <Loading />
  return (
    <>
      <PageHeader
        title="Obchodné hovory"
        sub="Každý obchodný hovor dostane hodnotenie. Obchodník ho dostane ako tiket, vedúci vidí skóre v profile."
        actions={(data.me_is_sales || data.lead) && <Button kind="primary" onClick={() => setSim(true)}>Simulovať obchodný hovor</Button>}
      />
      {data.items.length === 0 ? (
        <Empty>Hodnotenia hovorov vidia obchodníci (svoje) a vedúci obchodu, manažér a administrátor (všetky).</Empty>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {data.items.map((r) => (
            <RepCard key={r.id} r={r} />
          ))}
        </div>
      )}
      <RubricPanel teamWin={data.team_win_rate} />
      {sim && <Simulate reps={data.items} lead={data.lead} onClose={() => setSim(false)} />}
    </>
  )
}

function RepCard({ r }: { r: Rep }) {
  return (
    <a href={`#coaching/rep/${r.id}`} className="block rounded border border-line bg-panel p-4 hover:bg-hover">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-semibold">{r.name}</p>
          <p className="text-[13px] text-muted">{r.role === 'supervisor' ? 'Vedúci obchodu' : 'Obchodník'}, {r.reviews_90d} hodnotených hovorov za 90 dní</p>
        </div>
        <p className="shrink-0 text-right leading-none">
          <span className={`num text-3xl font-semibold ${scoreClass(r.score)}`}>{r.score ?? '–'}</span>
          <span className="text-[13px] text-muted"> / 100</span>
        </p>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-0.5 text-[13px]">
        <dt className="text-muted">Kvalita hovorov</dt>
        <dd className="num text-right">{r.quality ?? '–'}</dd>
        <dt className="text-muted">Výsledky obchodov</dt>
        <dd className="num text-right">{r.results}</dd>
        <dt className="text-muted">Najsilnejší v</dt>
        <dd className="text-right">{r.best ?? '–'}</dd>
        <dt className="text-muted">Zlepšiť</dt>
        <dd className="text-right">{r.weakest ?? '–'}</dd>
      </dl>
      <Trend values={r.trend} />
    </a>
  )
}

/** Score of the last calls as small columns, oldest on the left. */
function Trend({ values }: { values: number[] }) {
  if (!values.length) return null
  return (
    <div className="mt-3">
      <div className="flex h-10 items-end gap-1" aria-label={`Skóre posledných hovorov: ${values.join(', ')}`}>
        {values.map((v, i) => (
          <div key={i} className="flex-1" title={`${v}/100`} style={{ height: `${Math.max(4, v)}%`, background: v >= 75 ? '#2e6b3a' : v >= 55 ? '#8f8f8a' : '#b3261e' }} />
        ))}
      </div>
      <p className="mt-1 text-[12px] text-muted">Posledných {values.length} hovorov, najstarší vľavo</p>
    </div>
  )
}

function RubricPanel({ teamWin }: { teamWin: number }) {
  const { data } = useData<Rubric>('/coaching/rubric')
  if (!data) return null
  const q = Math.round(data.quality_share * 100)
  return (
    <Panel title="Ako sa hodnotí" className="mt-4">
      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <table className="w-full text-[14px]">
          <thead>
            <tr className="text-left text-[13px] text-muted">
              <th className="pb-1 font-normal">Časť hovoru</th>
              <th className="pb-1 text-right font-normal">Váha</th>
              <th className="pb-1 pl-4 font-normal">Za 5 bodov</th>
            </tr>
          </thead>
          <tbody>
            {data.criteria.map((c) => (
              <tr key={c.key} className="border-t border-line align-top">
                <td className="py-1.5 font-medium">{c.label}</td>
                <td className="num whitespace-nowrap py-1.5 text-right">{c.weight} %</td>
                <td className="py-1.5 pl-4 text-muted">{c.good}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="space-y-2 text-[14px]">
          <p>
            Každá časť dostane 0 až 5 bodov a k nim citát z hovoru. Skóre hovoru je vážený priemer častí, ktoré sa dali posúdiť. Keď zákazník nemal námietku, táto časť sa nehodnotí a jej váha pripadne ostatným.
          </p>
          <p>
            Hodnotí sa priebeh hovoru, nie výsledok: aj prehraný obchod môže byť dobre vedený hovor. Prízvuk, nárečie ani gramatika sa nehodnotia.
          </p>
          <p>
            Skóre obchodníka je z {q} % kvalita hovorov za posledných {data.window_days} dní a zo {100 - q} % výsledky obchodov. Úspešnosť sa pri malom počte uzavretých obchodov ťahá k priemeru tímu ({teamWin} %), ako keby mal obchodník {data.prior_deals} obchody navyše, aby jeden šťastný obchod neurobil zo začiatočníka najlepšieho.
          </p>
          <p>
            Hovor pod {data.coach_below} bodov vytvorí vedúcemu úlohu na koučing. Hodnotí {data.ai ? 'Claude, pri chybe pravidlá' : 'sada pravidiel bez AI (Claude sa zapne v .env)'}.
          </p>
        </div>
      </div>
    </Panel>
  )
}

function Simulate({ reps, lead, onClose }: { reps: Rep[]; lead: boolean; onClose: () => void }) {
  const meta = useMeta()
  const [agent, setAgent] = useState(String(lead ? (reps.find((r) => r.id !== meta.me.id)?.id ?? meta.me.id) : meta.me.id))
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try {
      const r = await api<{ review_id: number; ticket_id: number; score: number; engine: string }>('/coaching/simulate', { method: 'POST', body: { agent_id: Number(agent) } })
      toast(`Hovor ohodnotený na ${r.score}/100, spätná väzba odišla ako tiket`)
      refreshAll()
      onClose()
      go(`coaching/review/${r.review_id}`)
    } catch (e) {
      toast((e as Error).message, true)
      setBusy(false)
    }
  }
  return (
    <Modal title="Simulovať obchodný hovor" onClose={onClose}>
      <div className="space-y-3 text-[14px]">
        <p>
          Ukážka vytvorí odchádzajúci hovor zo zoznamu firiem obchodníka s vymysleným prepisom. Prepis sa ohodnotí, obchodník dostane spätnú väzbu ako tiket v Obchodnom centre a skóre sa započíta do jeho profilu.
        </p>
        {lead && (
          <Field label="Obchodník">
            <Select value={agent} onChange={setAgent} options={reps.map((r) => [String(r.id), r.name])} />
          </Field>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Zrušiť</Button>
          <Button kind="primary" onClick={run} disabled={busy}>
            {busy ? 'Hodnotí sa…' : 'Zavolať a ohodnotiť'}
          </Button>
        </div>
      </div>
    </Modal>
  )
}

function RepProfile({ id }: { id: number }) {
  const { data } = useData<Profile>(`/coaching/reps/${id}`)
  if (!data) return <Loading />
  const rubric = Object.entries(data.criteria_avg)
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="coaching">Obchodné hovory</Link> / profil
      </p>
      <PageHeader title={data.name} sub={`${data.role === 'supervisor' ? 'Vedúci obchodu' : 'Obchodník'}, ${data.reviews_total} hodnotených hovorov`} />
      <div className="grid gap-4 lg:grid-cols-[1fr_2fr]">
        <Panel title="Obchodné skóre">
          <p className="leading-none">
            <span className={`num text-5xl font-semibold ${scoreClass(data.score)}`}>{data.score ?? '–'}</span>
            <span className="text-muted"> / 100</span>
          </p>
          <dl className="mt-4 grid grid-cols-[1fr_auto] gap-y-1 text-[14px]">
            <dt className="text-muted">Kvalita hovorov (70 %)</dt>
            <dd className="num">{data.quality ?? '–'}</dd>
            <dt className="text-muted">Výsledky obchodov (30 %)</dt>
            <dd className="num">{data.results}</dd>
            <dt className="text-muted">Vyhrané / prehrané obchody</dt>
            <dd className="num">
              {data.won} / {data.lost}
            </dd>
            <dt className="text-muted">Skutočná úspešnosť</dt>
            <dd className="num">{data.raw_win_rate === null ? '–' : `${data.raw_win_rate} %`}</dd>
            <dt className="text-muted">Hodnota vyhraných</dt>
            <dd className="num">{money(data.won_value)}</dd>
            <dt className="text-muted">Otvorené obchody</dt>
            <dd className="num">{data.open_deals}</dd>
          </dl>
          <Trend values={data.trend} />
        </Panel>
        <Panel title="Časti hovoru, priemer posledných 10">
          <div className="space-y-2">
            {rubric.map(([key, v]) => (
              <div key={key} className="grid grid-cols-[minmax(120px,40%)_1fr_auto] items-center gap-3 text-[14px]">
                <span>{LABEL[key] ?? key}</span>
                <div className="h-3 bg-field">
                  <div className="h-3" style={{ width: `${(v / 5) * 100}%`, background: v >= 3.75 ? '#2e6b3a' : v >= 2.75 ? '#8f8f8a' : '#b3261e' }} />
                </div>
                <span className="num w-10 text-right">{v.toFixed(1)}</span>
              </div>
            ))}
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <h3 className="mb-1 text-[13px] font-semibold">Opakovane silné</h3>
              {data.strengths.length ? (
                <ul className="text-[14px]">
                  {data.strengths.map(([l, n]) => (
                    <li key={l}>
                      {l} <span className="text-muted">({n}× zo 10)</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[14px] text-muted">Zatiaľ nič opakované.</p>
              )}
            </div>
            <div>
              <h3 className="mb-1 text-[13px] font-semibold">Opakovane slabé</h3>
              {data.improvements.length ? (
                <ul className="text-[14px]">
                  {data.improvements.map(([l, n]) => (
                    <li key={l}>
                      {l} <span className="text-muted">({n}× zo 10)</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[14px] text-muted">Nič sa neopakuje.</p>
              )}
            </div>
          </div>
        </Panel>
      </div>
      <Panel title="Hodnotené hovory" className="mt-4" pad={false}>
        <div className="overflow-x-auto">
          <table className="w-full text-[14px]">
            <thead>
              <tr className="border-b border-line text-left text-[13px] text-muted">
                <th className="px-4 py-2 font-normal">Kedy</th>
                <th className="px-2 py-2 font-normal">Firma a typ hovoru</th>
                <th className="px-2 py-2 text-right font-normal">Skóre</th>
                <th className="hidden px-2 py-2 font-normal md:table-cell">Zhrnutie</th>
                {data.lead && <th className="hidden px-2 py-2 font-normal lg:table-cell">Poznámka pre vedúceho</th>}
                <th className="px-4 py-2 font-normal">Tiket</th>
              </tr>
            </thead>
            <tbody>
              {data.reviews.map((v) => (
                <tr key={v.id} className="cursor-pointer border-b border-line align-top last:border-0 hover:bg-hover" onClick={() => go(`coaching/review/${v.id}`)}>
                  <td className="whitespace-nowrap px-4 py-2">{dateTime(v.created_at)}</td>
                  <td className="px-2 py-2">
                    {v.company?.name ?? '–'}
                    <div className="text-[13px] text-muted">{v.scenario}</div>
                  </td>
                  <td className={`num px-2 py-2 text-right font-semibold ${scoreClass(v.score)}`}>{v.score}</td>
                  <td className="hidden max-w-md px-2 py-2 text-muted md:table-cell">{v.summary}</td>
                  {data.lead && <td className="hidden px-2 py-2 lg:table-cell">{v.manager_note}</td>}
                  <td className="whitespace-nowrap px-4 py-2">
                    {v.ticket && (
                      <>
                        {v.ticket.number}
                        <div className="text-[13px] text-muted">{STATUS[v.ticket.status] ?? v.ticket.status}</div>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  )
}

const LABEL: Record<string, string> = {
  opening: 'Otvorenie',
  discovery: 'Zisťovanie potrieb',
  value: 'Prínos pre zákazníka',
  objection: 'Práca s námietkou',
  next_step: 'Dohodnutý ďalší krok',
  talk_ratio: 'Pomer reči',
}

function Review({ id }: { id: number }) {
  const { data } = useData<ReviewDetail>(`/coaching/reviews/${id}`)
  if (!data) return <Loading />
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="coaching">Obchodné hovory</Link> / <Link to={`coaching/rep/${data.rep.id}`}>{data.rep.name}</Link> / hovor
      </p>
      <PageHeader
        title={`${data.company?.name ?? data.call.phone}: ${data.scenario}`}
        sub={`${dateTime(data.call.started_at)}, ${data.call.contact ?? data.call.phone}, ${seconds(data.call.duration_s)}, hodnotil(i) ${ENGINE[data.engine]}`}
        actions={data.ticket && <Button onClick={() => go(`tickets/${data.ticket!.id}`)}>Tiket {data.ticket.number}</Button>}
      />
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
        <div className="space-y-4">
          <Panel title="Hodnotenie">
            <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
              <p className="leading-none">
                <span className={`num text-5xl font-semibold ${scoreClass(data.score)}`}>{data.score}</span>
                <span className="text-muted"> / 100</span>
              </p>
              <p className="min-w-0 flex-1 text-[14px]">{data.summary}</p>
            </div>
            {data.manager_note && <p className="mt-3 border-l-2 border-warn pl-3 text-[14px]">Pre vedúceho: {data.manager_note}</p>}
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <h3 className="mb-1 text-[13px] font-semibold text-ok">Čo sa podarilo</h3>
                <ul className="list-disc space-y-1 pl-4 text-[14px]">{data.strengths.length ? data.strengths.map((s) => <li key={s}>{s}</li>) : <li className="text-muted">Nič výrazné.</li>}</ul>
              </div>
              <div>
                <h3 className="mb-1 text-[13px] font-semibold text-alert">Na čo sa zamerať</h3>
                <ul className="list-disc space-y-1 pl-4 text-[14px]">{data.improvements.length ? data.improvements.map((s) => <li key={s}>{s}</li>) : <li className="text-muted">Nič zásadné.</li>}</ul>
              </div>
            </div>
          </Panel>
          <Panel title="Po častiach" pad={false}>
            <ul className="divide-y divide-line">
              {data.criteria.map((c) => (
                <li key={c.key} className="px-4 py-3">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="font-medium">
                      {c.label} <span className="text-[13px] font-normal text-muted">váha {c.weight} %</span>
                    </p>
                    <p className={`num shrink-0 font-semibold ${c.score === null ? 'text-muted' : c.score >= 4 ? 'text-ok' : c.score <= 2 ? 'text-alert' : ''}`}>
                      {c.score === null ? 'nedá sa posúdiť' : `${c.score} / 5`}
                    </p>
                  </div>
                  <p className="text-[14px]">{c.comment}</p>
                  {c.evidence && <p className="mt-1 text-[13px] text-muted">„{c.evidence}“</p>}
                </li>
              ))}
            </ul>
          </Panel>
        </div>
        <Panel title="Prepis hovoru">
          <ol className="space-y-2 text-[14px]">
            {data.transcript.map(([who, text], i) => (
              <li key={i} className={who === 'Obchodník' ? '' : 'pl-6'}>
                <span className={`block text-[12px] ${who === 'Obchodník' ? 'font-semibold' : 'text-muted'}`}>{who === 'Obchodník' ? data.rep.name : (data.call.contact ?? 'Zákazník')}</span>
                {text}
              </li>
            ))}
          </ol>
        </Panel>
      </div>
    </>
  )
}
