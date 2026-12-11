import { useState } from 'react'
import { useData, type Ref } from '../api'
import { ACCENT, DayBars, GREY, HBars, INK, SplitBar } from '../charts'
import { money, num, seconds } from '../format'
import { CHANNEL, PRIORITY, STAGE } from '../labels'
import { Loading, PageHeader, Panel, Select, useMeta, useNames } from '../ui'

type Rep = {
  days: number
  summary: {
    created: number
    resolved: number
    open: number
    first_response_sla_pct: number | null
    resolution_sla_pct: number | null
    median_first_response_min: number | null
    median_resolution_h: number | null
    csat: number | null
    csat_responses: number
    won_value: number
    win_rate_pct: number | null
  }
  volume: { day: string; created: number; resolved: number; calls: number }[]
  by_department: { department_id: number; name: string; created: number; resolved: number; open: number; sla_pct: number | null }[]
  by_channel: Record<string, number>
  by_priority: Record<string, number>
  by_category: [string, number][]
  csat_distribution: Record<string, number>
  backlog_age: { bucket: string; count: number }[]
  leaderboard: { agent: Ref; department_id: number; resolved: number; calls: number; csat: number | null }[]
  calls: { total: number; answered: number; missed: number; avg_duration_s: number }
  sms: { sent: number; delivered: number; failed: number; cost_eur: number }
  email: { in: number; out: number }
  pipeline: { stage: string; count: number; value: number; weighted: number }[]
}

const SLA_TARGET = 90

export function Reports() {
  const meta = useMeta()
  const names = useNames()
  const [days, setDays] = useState('30')
  const [dept, setDept] = useState('')
  const { data: r } = useData<Rep>('/reports', { days, department_id: dept })
  if (!r) return <Loading />
  const s = r.summary
  const pct = (v: number | null) => (v === null ? 'bez dát' : `${num(v, 1)} %`)
  const tiles: [string, string, string][] = [
    ['Nové tikety', num(s.created), ''],
    ['Vyriešené', num(s.resolved), ''],
    ['Otvorené teraz', num(s.open), ''],
    ['Prvá odpoveď v SLA', pct(s.first_response_sla_pct), s.first_response_sla_pct !== null && s.first_response_sla_pct < SLA_TARGET ? 'text-alert' : ''],
    ['Vyriešenie v SLA', pct(s.resolution_sla_pct), s.resolution_sla_pct !== null && s.resolution_sla_pct < SLA_TARGET ? 'text-alert' : ''],
    ['Medián prvej odpovede', s.median_first_response_min === null ? 'bez dát' : `${num(s.median_first_response_min)} min`, ''],
    ['Medián vyriešenia', s.median_resolution_h === null ? 'bez dát' : `${num(s.median_resolution_h, 1)} h`, ''],
    ['Spokojnosť zákazníkov', s.csat === null ? 'bez dát' : `${num(s.csat, 2)} z 5`, ''],
  ]
  return (
    <div>
      <PageHeader
        title="Reporty"
        sub={`Spočítané z dát v aplikácii za posledných ${r.days} dní. Cieľ SLA je ${SLA_TARGET} %, hodnoty pod cieľom sú červené.`}
        actions={
          <>
            <Select
              ariaLabel="Obdobie"
              value={days}
              onChange={setDays}
              options={[
                ['7', 'Posledných 7 dní'],
                ['14', 'Posledných 14 dní'],
                ['30', 'Posledných 30 dní'],
                ['60', 'Posledných 60 dní'],
              ]}
            />
            <Select ariaLabel="Oddelenie" value={dept} onChange={setDept} placeholder="Všetky oddelenia" options={meta.departments.map((d) => [d.id, d.name])} />
          </>
        }
      />
      <div className="mb-4 grid grid-cols-2 divide-line rounded border border-line bg-panel sm:grid-cols-4 xl:grid-cols-8 xl:divide-x">
        {tiles.map(([l, v, c]) => (
          <div key={l} className="px-4 py-3">
            <div className="text-[13px] text-muted">{l}</div>
            <div className={`num text-lg font-semibold ${c}`}>{v}</div>
          </div>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Tikety a hovory po dňoch" className="xl:col-span-2">
          <DayBars
            data={r.volume}
            series={[
              { key: 'created', label: 'Nové tikety', color: INK },
              { key: 'resolved', label: 'Vyriešené', color: GREY },
              { key: 'calls', label: 'Hovory', color: ACCENT },
            ]}
          />
        </Panel>
        <Panel title="Oddelenia" pad={false}>
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Oddelenie</th>
                <th className="px-2 py-2 text-right font-normal">Nové</th>
                <th className="px-2 py-2 text-right font-normal">Vyriešené</th>
                <th className="px-2 py-2 text-right font-normal">Otvorené</th>
                <th className="px-4 py-2 text-right font-normal">V SLA</th>
              </tr>
            </thead>
            <tbody>
              {r.by_department.map((d) => (
                <tr key={d.department_id} className="border-b border-line last:border-0">
                  <td className="px-4 py-2">{d.name}</td>
                  <td className="num px-2 py-2 text-right">{d.created}</td>
                  <td className="num px-2 py-2 text-right">{d.resolved}</td>
                  <td className="num px-2 py-2 text-right">{d.open}</td>
                  <td className={`num px-4 py-2 text-right ${d.sla_pct !== null && d.sla_pct < SLA_TARGET ? 'font-semibold text-alert' : ''}`}>{pct(d.sla_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
        <Panel title="Vek otvorených tiketov">
          <HBars rows={r.backlog_age.map((b) => [b.bucket, b.count])} />
          <h3 className="mb-2 mt-5 text-[13px] text-muted">Najčastejšie kategórie v období</h3>
          <HBars rows={r.by_category} color={GREY} />
        </Panel>
        <Panel title="Kanály a priority">
          <h3 className="mb-2 text-[13px] text-muted">Ako tikety prišli</h3>
          <SplitBar
            parts={Object.entries(r.by_channel)
              .sort((a, b) => b[1] - a[1])
              .map(([k, v], i) => ({ label: CHANNEL[k] ?? k, value: v, color: [INK, ACCENT, '#6f8fb3', GREY, '#dcdcd7'][i % 5] }))}
          />
          <h3 className="mb-2 mt-5 text-[13px] text-muted">Priorita</h3>
          <SplitBar
            parts={['urgent', 'high', 'normal', 'low'].map((p, i) => ({ label: PRIORITY[p], value: r.by_priority[p] ?? 0, color: ['#b3261e', '#c98a2b', GREY, '#dcdcd7'][i] }))}
          />
          <h3 className="mb-2 mt-5 text-[13px] text-muted">Hodnotenie po vyriešení, {r.summary.csat_responses} odpovedí</h3>
          <HBars rows={['5', '4', '3', '2', '1'].map((k) => [`${k} z 5`, r.csat_distribution[k] ?? 0])} color={ACCENT} />
        </Panel>
        <Panel title="Komunikácia">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2">
            {[
              ['Hovory', num(r.calls.total)],
              ['Prijaté hovory', num(r.calls.answered)],
              ['Zmeškané hovory', num(r.calls.missed)],
              ['Priemerná dĺžka hovoru', seconds(r.calls.avg_duration_s)],
              ['Prijaté e-maily', num(r.email.in)],
              ['Odoslané e-maily', num(r.email.out)],
              ['Odoslané SMS', num(r.sms.sent)],
              ['Nedoručené SMS', num(r.sms.failed)],
              ['Cena SMS', money(r.sms.cost_eur, 2)],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between border-b border-line py-1">
                <dt className="text-muted">{k}</dt>
                <dd className="num">{v}</dd>
              </div>
            ))}
          </dl>
        </Panel>
        <Panel title="Agenti s najviac vyriešenými tiketmi" pad={false}>
          <table className="w-full text-left">
            <thead className="text-[13px] text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Agent</th>
                <th className="px-2 py-2 text-right font-normal">Vyriešené</th>
                <th className="px-2 py-2 text-right font-normal">Hovory</th>
                <th className="px-4 py-2 text-right font-normal">Hodnotenie</th>
              </tr>
            </thead>
            <tbody>
              {r.leaderboard.map((l) => (
                <tr key={l.agent.id} className="border-b border-line last:border-0">
                  <td className="px-4 py-2">
                    {l.agent.name}
                    <div className="text-[13px] text-muted">{names.dept(l.department_id)}</div>
                  </td>
                  <td className="num px-2 py-2 text-right">{l.resolved}</td>
                  <td className="num px-2 py-2 text-right">{l.calls}</td>
                  <td className="num px-4 py-2 text-right">{l.csat === null ? 'bez dát' : num(l.csat, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
        <Panel title="Obchod" className="xl:col-span-2">
          <p className="mb-3 text-muted">
            Vyhraté za obdobie {money(s.won_value)}
            {s.win_rate_pct !== null && `, úspešnosť uzavretých obchodov ${num(s.win_rate_pct, 1)} %`}.
          </p>
          <HBars rows={r.pipeline.map((p) => [`${STAGE[p.stage]} (${p.count})`, p.value])} format={(v) => money(v)} />
        </Panel>
      </div>
    </div>
  )
}
