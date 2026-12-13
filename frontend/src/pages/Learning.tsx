import { useState } from 'react'
import { api, refreshAll, useData } from '../api'
import { date, dateTime } from '../format'
import { Button, Empty, Field, Input, Link, Loading, Modal, PageHeader, Panel, Select, Tabs, go, toast } from '../ui'

type Path = { key: string; name: string }
type Assignment = {
  id: number
  key: string
  name: string
  done: number
  total: number
  percent: number
  learned: number
  questions: number
  assigned_by: string | null
  assigned_at: string
  due_at: string
  completed_at: string | null
  overdue: boolean
}
type Ask = { id: number; question: string; answer: string; answered: boolean; engine: string; helpful: boolean | null; resolved: boolean; article_ids: number[]; created_at: string }
type Me = { assignments: Assignment[]; due: number; own_path: string | null; paths: Path[]; recent: Ask[]; lead: boolean; ai: boolean }
type Lesson = { article_id: number; title: string; category: string; questions: number; right: number; done: boolean; started: boolean }
type PathView = Path & { lessons: Lesson[]; done: number; total: number; percent: number; learned: number; questions: number }
type Question = { id: number; question: string; options: string[]; source?: string; box: number; answered_right?: boolean; article?: { id: number; title: string } }
type Result = { right: boolean; correct: number; correct_text: string; why: string; box: number; next_at: string }
type TeamRow = Assignment & { agent: { id: number; name: string }; accuracy: number | null; due: number; last_at: string | null }
type Team = {
  assignments: TeamRow[]
  missed: { question_id: number; question: string; article: { id: number; title: string }; wrong_pct: number; people: number }[]
  gaps: (Ask & { agent: string | null })[]
  unhelpful: (Ask & { agent: string | null })[]
  agents: { id: number; name: string }[]
  paths: Path[]
}

const BOX = ['', 'zajtra', 'o 3 dni', 'o týždeň', 'o mesiac, je naučená']

export function Learning({ route }: { route: string[] }) {
  const [, kind, id] = route
  if (kind === 'path' && id) return <PathPage pathKey={id} />
  if (kind === 'lesson' && id) return <LessonPage id={Number(id)} />
  if (kind === 'review') return <ReviewPage />
  return <Overview team={kind === 'team'} />
}

function Overview({ team }: { team: boolean }) {
  const { data } = useData<Me>('/learning/me')
  if (!data) return <Loading />
  return (
    <>
      <PageHeader title="Zaškolenie" sub="Kurzy zo znalostnej bázy, krátke testy a bot, ktorý odpovedá len z článkov a vždy povie odkiaľ." />
      {data.lead && (
        <div className="mb-4">
          <Tabs<'me' | 'team'>
            value={team ? 'team' : 'me'}
            onChange={(v) => go(v === 'team' ? 'learning/team' : 'learning')}
            tabs={[
              ['me', 'Moje zaškolenie'],
              ['team', 'Tím'],
            ]}
          />
        </div>
      )}
      {team && data.lead ? <TeamView /> : <MyView data={data} />}
    </>
  )
}

function Progress({ percent }: { percent: number }) {
  return (
    <div className="h-2 w-full rounded bg-field" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-2 rounded bg-ink" style={{ width: `${percent}%` }} />
    </div>
  )
}

function MyView({ data }: { data: Me }) {
  return (
    <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
      <div className="min-w-0 space-y-4">
        <AskPanel recent={data.recent} />
        <Panel title="Moje kurzy">
          {data.assignments.length === 0 ? (
            <p className="text-[14px] text-muted">Zatiaľ vám nikto nepridelil kurz. {data.own_path && <Link to={`learning/path/${data.own_path}`}>Prejsť si kurz svojho oddelenia</Link>}</p>
          ) : (
            <div className="space-y-3">
              {data.assignments.map((a) => (
                <a key={a.id} href={`#learning/path/${a.key}`} className="block rounded border border-line p-3 hover:bg-hover">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p className="font-semibold">{a.name}</p>
                    <p className="num text-[13px] text-muted">
                      {a.done} z {a.total} lekcií
                    </p>
                  </div>
                  <div className="mt-2">
                    <Progress percent={a.percent} />
                  </div>
                  <p className={`mt-1 text-[13px] ${a.overdue ? 'text-alert' : 'text-muted'}`}>
                    {a.completed_at ? `Dokončené ${date(a.completed_at)}` : `${a.overdue ? 'Po termíne, termín bol' : 'Termín'} ${date(a.due_at)}`}
                    {a.assigned_by && ` · pridelil(a) ${a.assigned_by}`}
                  </p>
                </a>
              ))}
            </div>
          )}
        </Panel>
      </div>
      <div className="min-w-0 space-y-4">
        <Panel title="Opakovanie">
          <p className="text-[14px]">
            {data.due ? (
              <>
                Na zopakovanie čaká <b className="num">{data.due}</b> {data.due === 1 ? 'otázka' : data.due < 5 ? 'otázky' : 'otázok'}.
              </>
            ) : (
              'Dnes nemáte čo opakovať.'
            )}
          </p>
          <p className="mt-1 text-[13px] text-muted">Otázku, ktorú pokazíte, dostanete zajtra znova. Správnu o 3 dni, potom o týždeň, potom je naučená.</p>
          {data.due > 0 && (
            <Button kind="primary" className="mt-3" onClick={() => go('learning/review')}>
              Opakovať teraz
            </Button>
          )}
        </Panel>
        <Panel title="Všetky kurzy">
          <ul className="space-y-1 text-[14px]">
            {data.paths.map((p) => (
              <li key={p.key}>
                <Link to={`learning/path/${p.key}`}>{p.name}</Link>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  )
}

function AskPanel({ recent }: { recent: Ask[] }) {
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<(Ask & { sources: { id: number; title: string; quote: string }[] }) | null>(null)
  const ask = async () => {
    setBusy(true)
    try {
      setRes(await api('/learning/ask', { method: 'POST', body: { question: q } }))
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  const feedback = async (helpful: boolean) => {
    if (!res) return
    await api(`/learning/asks/${res.id}/feedback`, { method: 'POST', body: { helpful } })
    setRes({ ...res, helpful })
    toast('Ďakujeme, vedúci uvidí odpovede, ktoré nepomohli')
  }
  return (
    <Panel title="Opýtajte sa znalostnej bázy">
      <form
        className="flex flex-col gap-2 sm:flex-row"
        onSubmit={(e) => {
          e.preventDefault()
          if (q.trim().length >= 5) void ask()
        }}
      >
        <Input className="flex-1" placeholder="Napr. Čo znamená chyba E12 na kávovare?" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button kind="primary" type="submit" disabled={busy || q.trim().length < 5}>
          {busy ? 'Hľadám…' : 'Opýtať sa'}
        </Button>
      </form>
      {res && (
        <div className={`mt-3 rounded border p-3 text-[14px] ${res.answered ? 'border-line' : 'border-warn'}`}>
          <p>{res.answer}</p>
          {res.sources.map((s) => (
            <p key={s.id} className="mt-1 text-[13px] text-muted">
              Zdroj: <Link to={`kb/${s.id}`}>{s.title}</Link>
            </p>
          ))}
          {res.answered && (
            <div className="mt-2 flex items-center gap-2 text-[13px]">
              {res.helpful === null ? (
                <>
                  <span className="text-muted">Pomohla odpoveď?</span>
                  <Button small onClick={() => feedback(true)}>
                    Áno
                  </Button>
                  <Button small onClick={() => feedback(false)}>
                    Nie
                  </Button>
                </>
              ) : (
                <span className="text-muted">Ďakujeme za spätnú väzbu.</span>
              )}
            </div>
          )}
        </div>
      )}
      {!res && recent.length > 0 && (
        <div className="mt-3">
          <p className="text-[13px] text-muted">Naposledy ste sa pýtali:</p>
          <ul className="mt-1 space-y-1 text-[14px]">
            {recent.map((a) => (
              <li key={a.id}>
                <button type="button" className="text-left hover:underline" onClick={() => setQ(a.question)}>
                  {a.question}
                </button>
                {!a.answered && <span className="ml-2 text-[12px] text-warn">bez odpovede</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="mt-3 text-[12px] text-muted">Bot odpovedá len z publikovaných článkov. Keď odpoveď nenájde, povie to a otázku uvidí vedúci ako medzeru v znalostiach.</p>
    </Panel>
  )
}

function PathPage({ pathKey }: { pathKey: string }) {
  const { data } = useData<PathView>(`/learning/paths/${pathKey}`)
  if (!data) return <Loading />
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="learning">Zaškolenie</Link> / kurz
      </p>
      <PageHeader title={data.name} sub={`${data.done} z ${data.total} lekcií hotových · ${data.learned} z ${data.questions} otázok naučených`} />
      <div className="mb-4 max-w-xl">
        <Progress percent={data.percent} />
      </div>
      <Panel pad={false}>
        <ol className="divide-y divide-line">
          {data.lessons.map((l, i) => (
            <li key={l.article_id}>
              <a href={`#learning/lesson/${l.article_id}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-hover">
                <div className="min-w-0">
                  <p className="font-medium">
                    {i + 1}. {l.title}
                  </p>
                  <p className="text-[13px] text-muted">
                    {l.category} · {l.questions} {l.questions === 1 ? 'otázka' : 'otázky'}
                  </p>
                </div>
                <span className={`shrink-0 text-[13px] font-semibold ${l.done ? 'text-ok' : l.started ? 'text-warn' : 'text-muted'}`}>
                  {l.done ? 'hotovo' : l.started ? `${l.right}/${l.questions}` : 'začať'}
                </span>
              </a>
            </li>
          ))}
        </ol>
      </Panel>
    </>
  )
}

function LessonPage({ id }: { id: number }) {
  const { data } = useData<{ article: { id: number; title: string; category: string; body: string; department: string }; questions: Question[]; can_draft: boolean }>(`/learning/lessons/${id}`)
  if (!data) return <Loading />
  const a = data.article
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="learning">Zaškolenie</Link> / lekcia
      </p>
      <PageHeader title={a.title} sub={`${a.department} · ${a.category}`} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="1. Prečítajte si článok">
          <p className="whitespace-pre-wrap text-[15px] leading-relaxed">{a.body}</p>
          <p className="mt-3 text-[13px]">
            <Link to={`kb/${a.id}`}>Otvoriť v znalostnej báze</Link>
          </p>
        </Panel>
        <Panel title="2. Overte sa" actions={data.can_draft && <DraftButton id={a.id} />}>
          {data.questions.length === 0 ? <p className="text-[14px] text-muted">K tomuto článku zatiaľ nie sú otázky.</p> : <Quiz questions={data.questions} />}
        </Panel>
      </div>
    </>
  )
}

function DraftButton({ id }: { id: number }) {
  const [busy, setBusy] = useState(false)
  return (
    <Button
      small
      disabled={busy}
      onClick={async () => {
        setBusy(true)
        try {
          const r = await api<{ added: number }>(`/learning/lessons/${id}/draft`, { method: 'POST' })
          toast(`Claude navrhol ${r.added} otázky, sú označené na kontrolu`)
          refreshAll()
        } catch (e) {
          toast((e as Error).message, true)
        }
        setBusy(false)
      }}
    >
      Navrhnúť otázky (Claude)
    </Button>
  )
}

function Quiz({ questions, onDone }: { questions: Question[]; onDone?: () => void }) {
  const [results, setResults] = useState<Record<number, Result & { choice: number }>>({})
  const answer = async (q: Question, choice: number) => {
    try {
      const r = await api<Result>('/learning/answer', { method: 'POST', body: { question_id: q.id, choice } })
      const next = { ...results, [q.id]: { ...r, choice } }
      setResults(next)
      if (Object.keys(next).length === questions.length) onDone?.()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  const answered = Object.values(results)
  return (
    <div className="space-y-5">
      {questions.map((q, i) => {
        const r = results[q.id]
        return (
          <fieldset key={q.id} className="text-[14px]">
            <legend className="font-medium">
              {i + 1}. {q.question}
              {q.source === 'claude' && <span className="ml-2 text-[12px] font-normal text-muted">návrh od Claude</span>}
            </legend>
            {q.article && <p className="text-[12px] text-muted">{q.article.title}</p>}
            <div className="mt-2 grid gap-1.5">
              {q.options.map((o, k) => {
                const state = !r
                  ? 'border-line hover:bg-hover'
                  : k === r.correct
                    ? 'border-ok bg-ok/10 font-medium'
                    : k === r.choice
                      ? 'border-alert bg-alert/10 line-through'
                      : 'border-line opacity-60'
                return (
                  <button key={k} type="button" disabled={!!r} onClick={() => answer(q, k)} className={`rounded border px-3 py-2 text-left ${state}`}>
                    {o}
                  </button>
                )
              })}
            </div>
            {r && (
              <p className={`mt-2 text-[13px] ${r.right ? 'text-ok' : 'text-alert'}`}>
                {r.right ? 'Správne.' : `Nesprávne, správne je: ${r.correct_text}.`}{' '}
                <span className="text-muted">
                  V článku: „{r.why}“ Otázka sa vráti {BOX[r.box]}.
                </span>
              </p>
            )}
          </fieldset>
        )
      })}
      {answered.length === questions.length && answered.length > 0 && (
        <p className="rounded border border-line p-3 text-[14px]">
          Výsledok: <b className="num">{answered.filter((r) => r.right).length}</b> z {questions.length} správne.{' '}
          {answered.every((r) => r.right) ? 'Lekcia je hotová.' : 'Chybné otázky dostanete zajtra na zopakovanie.'}
        </p>
      )}
    </div>
  )
}

function ReviewPage() {
  const { data } = useData<{ items: Question[]; due: number }>('/learning/review')
  if (!data) return <Loading />
  return (
    <>
      <p className="mb-1 text-[13px] text-muted">
        <Link to="learning">Zaškolenie</Link> / opakovanie
      </p>
      <PageHeader title="Opakovanie" sub={`${data.items.length} z ${data.due} otázok, ktoré sú na rade`} />
      <Panel>{data.items.length === 0 ? <Empty>Dnes nie je čo opakovať.</Empty> : <Quiz questions={data.items} onDone={refreshAll} />}</Panel>
    </>
  )
}

function TeamView() {
  const { data } = useData<Team>('/learning/team')
  const [assign, setAssign] = useState(false)
  if (!data) return <Loading />
  const resolve = async (id: number) => {
    await api(`/learning/asks/${id}/resolve`, { method: 'POST' })
    toast('Medzera označená ako vyriešená')
    refreshAll()
  }
  return (
    <div className="space-y-4">
      <Panel
        title="Pokrok v kurzoch"
        pad={false}
        actions={
          <Button small onClick={() => setAssign(true)}>
            Prideliť kurz
          </Button>
        }
      >
        {data.assignments.length === 0 ? (
          <p className="p-4 text-[14px] text-muted">Nikto z vášho oddelenia nemá pridelený kurz.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[14px]">
              <thead>
                <tr className="text-left text-[13px] text-muted">
                  <th className="px-4 py-2 font-normal">Človek</th>
                  <th className="px-4 py-2 font-normal">Kurz</th>
                  <th className="px-4 py-2 font-normal">Pokrok</th>
                  <th className="px-4 py-2 text-right font-normal">Úspešnosť</th>
                  <th className="px-4 py-2 text-right font-normal">Opakovať</th>
                  <th className="px-4 py-2 font-normal">Termín</th>
                </tr>
              </thead>
              <tbody>
                {data.assignments.map((a) => (
                  <tr key={a.id} className="border-t border-line">
                    <td className="whitespace-nowrap px-4 py-2 font-medium">{a.agent.name}</td>
                    <td className="px-4 py-2">{a.name}</td>
                    <td className="min-w-32 px-4 py-2">
                      <Progress percent={a.percent} />
                      <span className="num text-[12px] text-muted">
                        {a.done}/{a.total} lekcií
                      </span>
                    </td>
                    <td className="num px-4 py-2 text-right">{a.accuracy === null ? '–' : `${a.accuracy} %`}</td>
                    <td className="num px-4 py-2 text-right">{a.due}</td>
                    <td className={`whitespace-nowrap px-4 py-2 ${a.overdue ? 'text-alert' : ''}`}>{a.completed_at ? `hotovo ${date(a.completed_at)}` : date(a.due_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Otázky, na ktoré bot nevedel odpovedať">
          {data.gaps.length === 0 ? (
            <p className="text-[14px] text-muted">Žiadne. Znalostná báza zatiaľ stačí.</p>
          ) : (
            <ul className="divide-y divide-line text-[14px]">
              {data.gaps.map((g) => (
                <li key={g.id} className="flex items-start justify-between gap-3 py-2">
                  <div className="min-w-0">
                    <p>{g.question}</p>
                    <p className="text-[12px] text-muted">
                      {g.agent} · {dateTime(g.created_at)}
                    </p>
                  </div>
                  <Button small onClick={() => resolve(g.id)}>
                    Článok doplnený
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-[12px] text-muted">Každá otázka je námet na nový článok v znalostnej báze.</p>
        </Panel>
        <Panel title="Najčastejšie chyby v testoch">
          {data.missed.length === 0 ? (
            <p className="text-[14px] text-muted">Zatiaľ málo odpovedí.</p>
          ) : (
            <ul className="divide-y divide-line text-[14px]">
              {data.missed.map((m) => (
                <li key={m.question_id} className="py-2">
                  <div className="flex justify-between gap-3">
                    <p>{m.question}</p>
                    <span className="num shrink-0 font-semibold text-alert">{m.wrong_pct} %</span>
                  </div>
                  <p className="text-[12px] text-muted">
                    <Link to={`kb/${m.article.id}`}>{m.article.title}</Link> · {m.people} {m.people === 1 ? 'človek' : 'ľudia'}
                  </p>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-[12px] text-muted">Keď otázku zle zodpovie veľa ľudí, článok je možno nejasný.</p>
        </Panel>
      </div>
      {data.unhelpful.length > 0 && (
        <Panel title="Odpovede, ktoré nepomohli">
          <ul className="divide-y divide-line text-[14px]">
            {data.unhelpful.map((g) => (
              <li key={g.id} className="py-2">
                <p>{g.question}</p>
                <p className="text-[13px] text-muted">{g.answer}</p>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      {assign && <AssignModal team={data} onClose={() => setAssign(false)} />}
    </div>
  )
}

function AssignModal({ team, onClose }: { team: Team; onClose: () => void }) {
  const [agent, setAgent] = useState(String(team.agents[0]?.id ?? ''))
  const [path, setPath] = useState(team.paths[0]?.key ?? '')
  const [days, setDays] = useState('14')
  const save = async () => {
    try {
      await api('/learning/assign', { method: 'POST', body: { agent_id: Number(agent), path_key: path, days: Number(days) } })
      toast('Kurz pridelený')
      refreshAll()
      onClose()
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title="Prideliť kurz" onClose={onClose}>
      <div className="space-y-3 text-[14px]">
        <Field label="Človek">
          <Select value={agent} onChange={setAgent} options={team.agents.map((a) => [String(a.id), a.name])} />
        </Field>
        <Field label="Kurz">
          <Select value={path} onChange={setPath} options={team.paths.map((p) => [p.key, p.name])} />
        </Field>
        <Field label="Termín (dni)">
          <Input type="number" min={1} max={90} value={days} onChange={(e) => setDays(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Zrušiť</Button>
          <Button kind="primary" onClick={save}>
            Prideliť
          </Button>
        </div>
      </div>
    </Modal>
  )
}
