import { useEffect, useRef, useState } from 'react'
import { api, refreshAll, useData } from '../api'
import { dateTime } from '../format'
import { Button, Empty, Input, Link, Loading, PageHeader, Panel, Select, toast } from '../ui'

type LineInfo = { key: string; digit: string; name: string; does: string }
type Config = { phone: string; menu: string; lines: LineInfo[]; callers: { phone: string; name: string; company: string }[]; ai: boolean }
type Turn = { role: 'caller' | 'agent' | 'tool'; text: string; data: { tool?: string; input?: Record<string, unknown>; output?: unknown }; at: string }
type VoiceCall = {
  id: number
  line: string
  line_name: string
  phone: string
  company: { id: number; name: string } | null
  contact: string | null
  status: string
  status_text: string
  engine: string
  transferred_to: string | null
  reason: string
  order: string | null
  started_at: string
  turns?: Turn[]
}
type Log = { items: VoiceCall[]; stats: { resolved: number; ordered: number; transferred: number; ended: number; total: number; handled_pct: number } }

const STATUS_CLASS: Record<string, string> = { resolved: 'text-ok', ordered: 'text-ok', transferred: 'text-warn', ended: 'text-muted', active: 'text-ink' }
const TOOL_SK: Record<string, string> = {
  knowledge: 'hľadá v znalostnej báze',
  orders: 'pozerá objednávky a faktúry',
  find_company: 'hľadá firmu',
  catalog: 'pozerá cenník',
  create_order: 'vytvára objednávku',
  transfer: 'prepája na človeka',
  end_call: 'ukončuje hovor',
}

// The browser's own speech APIs: recognition exists in Chrome and Edge, synthesis almost everywhere.
type Recognition = {
  lang: string
  interimResults: boolean
  start: () => void
  stop: () => void
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onend: (() => void) | null
}
function recognition(): Recognition | null {
  const w = window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition }
  const R = w.SpeechRecognition ?? w.webkitSpeechRecognition
  return R ? new R() : null
}
function speak(text: string) {
  if (!('speechSynthesis' in window)) return
  window.speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(text)
  u.lang = 'sk-SK'
  window.speechSynthesis.speak(u)
}

export function Voice({ route }: { route: string[] }) {
  const id = route[1] ? Number(route[1]) : null
  const { data: cfg } = useData<Config>('/voice/config')
  if (!cfg) return <Loading />
  return (
    <>
      <PageHeader
        title="Hlasová linka"
        sub={`Jedno číslo ${cfg.phone}, tri linky. Virtuálny asistent vybaví, čo vie, a keď sa nepohne ďalej, prepojí na človeka so zhrnutím. Telefonát je simulovaný v prehliadači.`}
      />
      <div className="grid gap-4 lg:grid-cols-[minmax(320px,420px)_1fr]">
        <Phone cfg={cfg} />
        <div className="min-w-0">{id ? <CallDetail id={id} /> : <CallLog />}</div>
      </div>
    </>
  )
}

function Phone({ cfg }: { cfg: Config }) {
  const [caller, setCaller] = useState(cfg.callers[0]?.phone ?? '')
  const [stage, setStage] = useState<'idle' | 'menu' | 'call'>('idle')
  const [call, setCall] = useState<VoiceCall | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [voiceOn, setVoiceOn] = useState(true)
  const [listening, setListening] = useState(false)
  const rec = useRef<Recognition | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const canListen = typeof window !== 'undefined' && recognition() !== null

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' })
  }, [call?.turns?.length])
  useEffect(() => {
    return () => {
      window.speechSynthesis?.cancel()
    }
  }, [])

  const say = (t: string) => voiceOn && speak(t)
  const dial = () => {
    setStage('menu')
    say(cfg.menu)
  }
  const pick = async (line: string) => {
    setBusy(true)
    try {
      const c = await api<VoiceCall>('/voice/calls', { method: 'POST', body: { line, phone: caller } })
      setCall(c)
      setStage('call')
      say(c.turns?.at(-1)?.text ?? '')
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  const send = async (t: string) => {
    if (!call || !t.trim()) return
    setBusy(true)
    setText('')
    try {
      const c = await api<VoiceCall>(`/voice/calls/${call.id}/say`, { method: 'POST', body: { text: t } })
      setCall(c)
      say(c.turns?.filter((x) => x.role === 'agent').at(-1)?.text ?? '')
      if (c.status !== 'active') refreshAll()
    } catch (e) {
      toast((e as Error).message, true)
    }
    setBusy(false)
  }
  const hangup = async () => {
    window.speechSynthesis?.cancel()
    if (call?.status === 'active') await api(`/voice/calls/${call.id}/hangup`, { method: 'POST' })
    setCall(null)
    setStage('idle')
    refreshAll()
  }
  const listen = () => {
    const r = recognition()
    if (!r) return
    window.speechSynthesis?.cancel()
    r.lang = 'sk-SK'
    r.interimResults = false
    r.onresult = (e) => {
      const heard = e.results[0]?.[0]?.transcript ?? ''
      if (heard) void send(heard)
    }
    r.onend = () => setListening(false)
    rec.current = r
    setListening(true)
    r.start()
  }

  return (
    <Panel
      title={stage === 'call' && call ? `${call.line_name} · hovor` : 'Telefón zákazníka'}
      actions={
        <label className="flex items-center gap-1.5 text-[13px] text-muted">
          <input type="checkbox" checked={voiceOn} onChange={(e) => setVoiceOn(e.target.checked)} /> hlas
        </label>
      }
    >
      {stage === 'idle' && (
        <div className="space-y-3 text-[14px]">
          <label className="block">
            <span className="mb-1 block text-[13px] text-muted">Volá</span>
            <Select className="w-full" value={caller} onChange={setCaller} options={[...cfg.callers.map((c) => [c.phone, `${c.name}, ${c.company}`] as [string, string]), ['+421 911 000 111', 'Neznáme číslo']]} />
          </label>
          <p className="num text-center text-[22px] font-semibold tracking-wide">{cfg.phone}</p>
          <Button kind="primary" className="w-full" onClick={dial}>
            Zavolať
          </Button>
          <p className="text-[12px] text-muted">Odpovedá {cfg.ai ? 'Claude s nástrojmi do CRM' : 'asistent na pravidlách (Claude je vypnutý)'}. Hovoriť sa dá mikrofónom v Chrome alebo písať.</p>
        </div>
      )}
      {stage === 'menu' && (
        <div className="space-y-3 text-[14px]">
          <p className="rounded bg-field p-3">{cfg.menu}</p>
          <div className="grid gap-2">
            {cfg.lines.map((l) => (
              <button key={l.key} type="button" disabled={busy} onClick={() => pick(l.key)} className="flex items-center gap-3 rounded border border-line px-3 py-2 text-left hover:bg-hover">
                <span className="num flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-ink text-[17px] font-semibold">{l.digit}</span>
                <span>
                  <span className="block font-medium">{l.name}</span>
                  <span className="block text-[12px] text-muted">{l.does}</span>
                </span>
              </button>
            ))}
          </div>
          <Button className="w-full" onClick={hangup}>
            Zložiť
          </Button>
        </div>
      )}
      {stage === 'call' && call && (
        <div className="flex flex-col gap-3">
          <Transcript turns={call.turns ?? []} />
          <div ref={end} />
          {call.status === 'active' ? (
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                void send(text)
              }}
            >
              <Input className="min-w-0 flex-1" placeholder="Čo hovorí zákazník" value={text} onChange={(e) => setText(e.target.value)} disabled={busy} />
              {canListen && (
                <Button onClick={listen} disabled={busy || listening} title="Hovoriť do mikrofónu">
                  {listening ? 'Počúvam…' : 'Mikrofón'}
                </Button>
              )}
              <Button kind="primary" type="submit" disabled={busy || !text.trim()}>
                Povedať
              </Button>
            </form>
          ) : (
            <p className={`rounded border border-line p-3 text-[14px] font-medium ${STATUS_CLASS[call.status]}`}>
              Hovor skončil: {call.status_text}
              {call.transferred_to && `, prevzal(a) ${call.transferred_to}`}
              {call.order && `, objednávka ${call.order}`}.
            </p>
          )}
          <Button kind={call.status === 'active' ? 'danger' : 'default'} onClick={hangup}>
            {call.status === 'active' ? 'Zložiť' : 'Nový hovor'}
          </Button>
        </div>
      )}
    </Panel>
  )
}

function Transcript({ turns }: { turns: Turn[] }) {
  return (
    <ol className="space-y-2 text-[14px]">
      {turns.map((t, i) =>
        t.role === 'tool' ? (
          <li key={i} className="text-center text-[12px] text-muted">
            asistent {TOOL_SK[t.data.tool ?? ''] ?? t.text}
          </li>
        ) : (
          <li key={i} className={`flex ${t.role === 'caller' ? 'justify-end' : ''}`}>
            <p className={`max-w-[85%] rounded px-3 py-2 ${t.role === 'caller' ? 'bg-ink text-white' : 'border border-line bg-field'}`}>{t.text}</p>
          </li>
        ),
      )}
    </ol>
  )
}

function CallLog() {
  const { data } = useData<Log>('/voice/calls')
  if (!data) return <Loading />
  const s = data.stats
  return (
    <Panel title="Hovory s asistentom" pad={false}>
      <div className="grid grid-cols-2 gap-px border-b border-line bg-line sm:grid-cols-4">
        {[
          ['Vybavil sám', s.resolved],
          ['Objednávky', s.ordered],
          ['Prepojené na človeka', s.transferred],
          ['Vybavené bez človeka', `${s.handled_pct} %`],
        ].map(([l, v]) => (
          <div key={l} className="bg-panel px-4 py-3">
            <p className="num text-[20px] font-semibold">{v}</p>
            <p className="text-[12px] text-muted">{l}</p>
          </div>
        ))}
      </div>
      {data.items.length === 0 ? (
        <Empty>Zatiaľ žiadne hovory.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {data.items.map((c) => (
            <li key={c.id}>
              <a href={`#voice/${c.id}`} className="flex items-start justify-between gap-3 px-4 py-2.5 hover:bg-hover">
                <div className="min-w-0">
                  <p className="font-medium">
                    {c.line_name} · {c.company?.name ?? c.phone}
                  </p>
                  <p className="truncate text-[13px] text-muted">{c.reason || (c.order ? `Objednávka ${c.order}` : dateTime(c.started_at))}</p>
                </div>
                <div className="shrink-0 text-right text-[13px]">
                  <p className={`font-semibold ${STATUS_CLASS[c.status]}`}>{c.status_text}</p>
                  <p className="text-muted">{dateTime(c.started_at)}</p>
                </div>
              </a>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

function CallDetail({ id }: { id: number }) {
  const { data } = useData<VoiceCall>(`/voice/calls/${id}`)
  if (!data) return <Loading />
  return (
    <Panel title={`${data.line_name} · ${data.company?.name ?? data.phone}`} actions={<Link to="voice">Späť na zoznam</Link>}>
      <dl className="mb-4 grid grid-cols-2 gap-x-4 gap-y-1 text-[13px] sm:grid-cols-4">
        <dt className="text-muted">Výsledok</dt>
        <dd className={`font-semibold ${STATUS_CLASS[data.status]}`}>{data.status_text}</dd>
        <dt className="text-muted">Začiatok</dt>
        <dd>{dateTime(data.started_at)}</dd>
        <dt className="text-muted">Volajúci</dt>
        <dd>{data.contact ?? data.phone}</dd>
        <dt className="text-muted">Odpovedal</dt>
        <dd>{data.engine === 'claude' ? 'Claude' : 'pravidlá'}</dd>
        {data.transferred_to && (
          <>
            <dt className="text-muted">Prevzal(a)</dt>
            <dd>
              {data.transferred_to} · <Link to="calls">v hovoroch</Link>
            </dd>
          </>
        )}
        {data.reason && (
          <>
            <dt className="text-muted">Prečo</dt>
            <dd>{data.reason}</dd>
          </>
        )}
        {data.order && (
          <>
            <dt className="text-muted">Objednávka</dt>
            <dd>{data.company ? <Link to={`companies/${data.company.id}`}>{data.order}</Link> : data.order}</dd>
          </>
        )}
      </dl>
      <Transcript turns={data.turns ?? []} />
    </Panel>
  )
}
