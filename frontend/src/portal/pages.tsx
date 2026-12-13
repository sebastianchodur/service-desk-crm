import { useState, type FormEvent, type ReactNode } from 'react'
import { date, dateTime, money } from '../format'
import { Button, Empty, Field, Input, Loading, Textarea, go, toast } from '../ui'
import { papi, reload, usePortal, type Answer, type Article, type Contract, type Device, type Me, type Order, type Ticket } from './api'

function Title({ children, sub, action }: { children: ReactNode; sub?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold">{children}</h1>
        {sub && <p className="mt-1 text-muted">{sub}</p>}
      </div>
      {action}
    </div>
  )
}

function Box({ title, children, action }: { title?: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="rounded border border-line bg-panel">
      {title && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="font-semibold">{title}</h2>
          {action}
        </header>
      )}
      {children}
    </section>
  )
}

/** The hash query, e.g. #/new?eq=12 gives {eq: '12'}. */
function hashQuery(): URLSearchParams {
  return new URLSearchParams(window.location.hash.split('?')[1] ?? '')
}

/** When we promised to fix it. Past the promise we say so instead of showing an old date as a promise. */
function promiseText(t: Ticket): string {
  if (!t.promise) return `zmena ${date(t.updated_at)}`
  if (t.late) return `meškáme, termín bol ${dateTime(t.promise)}`
  return `vyriešime do ${dateTime(t.promise)}`
}

/** "1. Do this. 2. Then that." reads better as lines. */
function steps(text: string): string {
  return text.replace(/ (\d+)\. /g, '\n$1. ')
}

function statusColor(t: Ticket): string {
  if (t.status === 'pending') return 'text-alert font-semibold'
  if (t.status === 'resolved' || t.status === 'closed') return 'text-muted'
  return ''
}

// ---- home ----------------------------------------------------------------------------------
export function Home({ me }: { me: Me }) {
  const first = me.contact.name.split(' ')[0]
  const open = usePortal<{ items: Ticket[] }>('/tickets?status=open')
  const cells: [string, ReactNode, string, boolean][] = [
    ['#/tickets', me.open_tickets, 'otvorené hlásenia', false],
    ['#/tickets', me.waiting_for_you, 'čaká na vašu odpoveď', me.waiting_for_you > 0],
    ['#/orders', me.unpaid.count, me.unpaid.overdue ? `nezaplatené faktúry, ${me.unpaid.overdue} po splatnosti` : 'nezaplatené faktúry', me.unpaid.overdue > 0],
    ['#/equipment', me.next_service?.date ?? 'bez termínu', me.next_service ? `najbližšia prehliadka, ${me.next_service.model}` : 'najbližšia prehliadka', false],
  ]
  return (
    <>
      <Title
        sub={`${me.company.name}, zmluva ${me.company.tier}. ${me.company.promise}`}
        action={
          <Button kind="primary" className="h-10" onClick={() => go('/new')}>
            Nahlásiť poruchu alebo požiadavku
          </Button>
        }
      >
        Dobrý deň, {first}
      </Title>
      <div className="grid grid-cols-2 overflow-hidden rounded border border-line bg-panel md:grid-cols-4">
        {cells.map(([href, value, label, act], i) => (
          <a key={label} href={href} className={`block px-4 py-4 hover:bg-hover ${i % 2 ? 'border-l' : ''} ${i >= 2 ? 'border-t md:border-t-0' : ''} ${i === 2 ? 'md:border-l' : ''} border-line`}>
            <div className={`num text-xl font-semibold ${act ? 'text-alert' : ''}`}>{value}</div>
            <div className="mt-0.5 text-[13px] text-muted">{label}</div>
          </a>
        ))}
      </div>
      <div className="mt-6">
        <Box
          title="Otvorené hlásenia"
          action={
            <a href="#/tickets" className="text-[13px] underline">
              Všetky hlásenia
            </a>
          }
        >
          {!open.data ? <Loading /> : open.data.items.length === 0 ? <Empty>Nemáte žiadne otvorené hlásenie.</Empty> : <TicketList items={open.data.items.slice(0, 5)} />}
        </Box>
      </div>
      <p className="mt-6 text-muted">Ak vám zariadenie dymí, iskrí alebo cítite plyn, vypnite ho a volajte hneď +421 2 3300 4400, linka 3. Hlásenie cez portál čítame počas pracovného času.</p>
    </>
  )
}

// ---- tickets -------------------------------------------------------------------------------
function TicketList({ items }: { items: Ticket[] }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((t) => (
        <li key={t.number}>
          <a href={`#/ticket/${t.number}`} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-3 hover:bg-hover">
            <span className="min-w-0">
              <span className="block font-semibold">{t.subject}</span>
              <span className="block text-[13px] text-muted">
                {t.number}, {t.category}
                {t.equipment ? `, ${t.equipment.model}` : ''}
              </span>
            </span>
            <span className="sm:text-right">
              <span className={`block ${statusColor(t)}`}>{t.status_text}</span>
              <span className={`block text-[13px] ${t.late ? 'text-warn' : 'text-muted'}`}>{promiseText(t)}</span>
            </span>
          </a>
        </li>
      ))}
    </ul>
  )
}

export function Tickets() {
  const [tab, setTab] = useState<'open' | 'closed'>('open')
  const list = usePortal<{ items: Ticket[] }>(`/tickets?status=${tab}`)
  return (
    <>
      <Title
        sub="Všetko, čo ste nám nahlásili cez portál, e-mail aj telefón."
        action={
          <Button kind="primary" className="h-10" onClick={() => go('/new')}>
            Nové hlásenie
          </Button>
        }
      >
        Hlásenia
      </Title>
      <div className="mb-3 flex gap-1" role="tablist">
        {(
          [
            ['open', 'Otvorené'],
            ['closed', 'Vyriešené'],
          ] as const
        ).map(([v, l]) => (
          <button
            key={v}
            type="button"
            role="tab"
            aria-selected={tab === v}
            onClick={() => setTab(v)}
            className={`rounded border px-3 py-1.5 ${tab === v ? 'border-ink bg-ink text-white' : 'border-line bg-panel hover:bg-hover'}`}
          >
            {l}
          </button>
        ))}
      </div>
      <Box>
        {!list.data ? (
          <Loading />
        ) : list.data.items.length === 0 ? (
          <Empty>{tab === 'open' ? 'Nemáte žiadne otvorené hlásenie.' : 'Zatiaľ nič vyriešené.'}</Empty>
        ) : (
          <TicketList items={list.data.items} />
        )}
      </Box>
    </>
  )
}

export function TicketView({ number }: { number: string }) {
  const t = usePortal<Ticket>(`/tickets/${number}`)
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  if (t.error) return <Empty>{t.error.message}</Empty>
  if (!t.data) return <Loading />
  const d = t.data
  const send = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await papi(`/tickets/${number}/reply`, { body })
      setBody('')
      toast(d.status === 'resolved' ? 'Hlásenie sme znova otvorili' : 'Odpoveď je odoslaná')
      reload()
    } catch (err) {
      toast((err as Error).message, true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <a href="#/tickets" className="text-[13px] text-muted underline">
        Späť na hlásenia
      </a>
      <Title sub={`${d.number}, ${d.category}, rieši ${d.department}`}>{d.subject}</Title>
      <div className="grid gap-6 md:grid-cols-[1fr_260px]">
        <div className="flex flex-col gap-4">
          <Box title="Správy">
            <ol className="divide-y divide-line">
              {d.messages?.map((m, i) => (
                <li key={i} className={`px-4 py-3 ${m.from === 'us' ? 'bg-hover' : ''}`}>
                  <div className="flex flex-wrap justify-between gap-2 text-[13px] text-muted">
                    <span className="font-semibold text-ink">{m.mine ? `${m.who} (vy)` : m.who}</span>
                    <span>{dateTime(m.at)}</span>
                  </div>
                  <p className="mt-1 whitespace-pre-line">{m.body}</p>
                </li>
              ))}
            </ol>
          </Box>
          {d.can_reply ? (
            <form onSubmit={send} className="flex flex-col gap-2">
              <Field label={d.status === 'resolved' ? 'Problém pretrváva? Napíšte nám a hlásenie znova otvoríme.' : 'Vaša odpoveď'}>
                <Textarea rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
              </Field>
              <div>
                <Button kind="primary" type="submit" disabled={busy || body.trim().length < 2}>
                  Odoslať
                </Button>
              </div>
            </form>
          ) : (
            d.status === 'closed' && <p className="text-muted">Hlásenie je uzavreté. Ak sa problém vrátil, založte prosím nové.</p>
          )}
          {d.can_rate && <Rate number={number} />}
          {d.satisfaction !== null && <p className="text-muted">Vaše hodnotenie: {d.satisfaction} z 5. Ďakujeme.</p>}
        </div>
        <div className="self-start">
          <Box>
            <dl className="divide-y divide-line text-[14px]">
              <Row k="Stav">
                <span className={statusColor(d)}>{d.status_text}</span>
              </Row>
              {d.promise && (
                <Row k={d.late ? 'Termín vyriešenia' : 'Vyriešime do'}>
                  <span className={d.late ? 'text-warn' : ''}>{d.late ? `${dateTime(d.promise)}, meškáme a ospravedlňujeme sa` : dateTime(d.promise)}</span>
                </Row>
              )}
              <Row k="Nahlásené">{dateTime(d.created_at)}</Row>
              {d.equipment && (
                <Row k="Zariadenie">
                  {d.equipment.model}, {d.equipment.location}
                </Row>
              )}
            </dl>
          </Box>
        </div>
      </div>
    </>
  )
}

function Row({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="px-4 py-2.5">
      <dt className="text-[13px] text-muted">{k}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function Rate({ number }: { number: string }) {
  const [score, setScore] = useState(0)
  const [comment, setComment] = useState('')
  const send = async () => {
    try {
      await papi(`/tickets/${number}/rating`, { score, comment })
      toast('Ďakujeme za hodnotenie')
      reload()
    } catch (err) {
      toast((err as Error).message, true)
    }
  }
  return (
    <Box title="Ako sme to zvládli?">
      <div className="flex flex-col gap-3 p-4">
        <div className="flex gap-1" role="radiogroup" aria-label="Hodnotenie od 1 do 5">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={score === n}
              onClick={() => setScore(n)}
              className={`num h-10 w-10 rounded border ${score === n ? 'border-ink bg-ink text-white' : 'border-line hover:bg-hover'}`}
            >
              {n}
            </button>
          ))}
          <span className="ml-2 self-center text-[13px] text-muted">1 zle, 5 výborne</span>
        </div>
        <Textarea rows={2} placeholder="Chcete niečo dodať? Nepovinné." value={comment} onChange={(e) => setComment(e.target.value)} />
        <div>
          <Button kind="primary" disabled={!score} onClick={send}>
            Odoslať hodnotenie
          </Button>
        </div>
      </div>
    </Box>
  )
}

// ---- new ticket ----------------------------------------------------------------------------
export function NewTicket({ me }: { me: Me }) {
  const devices = usePortal<{ items: Device[] }>('/equipment')
  const preset = hashQuery().get('eq')
  const [topic, setTopic] = useState(preset ? 'porucha' : '')
  const [urgency, setUrgency] = useState('')
  const [eq, setEq] = useState(preset ?? '')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [phone, setPhone] = useState(me.contact.phone)
  const [tip, setTip] = useState<Answer | null>(null)
  const [busy, setBusy] = useState(false)

  const lookForTip = async () => {
    const q = `${subject} ${body}`.trim()
    if (q.length < 8) return
    try {
      const a = await papi<Answer>('/ask', { question: q.slice(0, 300) })
      setTip(a.answered ? a : null)
    } catch {
      setTip(null)
    }
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      const t = await papi<Ticket>('/tickets', {
        topic,
        urgency,
        subject,
        body,
        equipment_id: eq ? Number(eq) : null,
        callback_phone: phone || null,
      })
      toast(`Hlásenie ${t.number} sme prijali`)
      reload()
      go(`/ticket/${t.number}`)
    } catch (err) {
      toast((err as Error).message, true)
      setBusy(false)
    }
  }
  const ready = topic && urgency && subject.trim().length >= 3 && body.trim().length >= 10
  return (
    <>
      <Title sub="Potvrdenie s číslom hlásenia vám príde e-mailom.">Nové hlásenie</Title>
      <form onSubmit={submit} className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="flex flex-col gap-5">
          <fieldset>
            <legend className="mb-2 font-semibold">Čoho sa to týka?</legend>
            <div className="divide-y divide-line rounded border border-line bg-panel">
              {me.topics.map((t) => (
                <label key={t.key} className="flex cursor-pointer gap-3 px-4 py-2.5 hover:bg-hover">
                  <input type="radio" name="topic" value={t.key} checked={topic === t.key} onChange={() => setTopic(t.key)} className="mt-1" />
                  <span>
                    <span className="block">{t.label}</span>
                    <span className="block text-[13px] text-muted">{t.hint}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          {(topic === 'porucha' || topic === 'pokladnica') && (
            <Field label="Ktoré zariadenie?">
              <select value={eq} onChange={(e) => setEq(e.target.value)} className="h-10 w-full rounded border border-line bg-panel px-2 outline-none focus:border-ink">
                <option value="">Neviem alebo nie je v zozname</option>
                {devices.data?.items.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.model}, {d.location}, {d.serial}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <fieldset>
            <legend className="mb-2 font-semibold">Ako veľmi to súri?</legend>
            <div className="flex flex-wrap gap-2">
              {me.urgency.map((u) => (
                <label key={u.key} className={`cursor-pointer rounded border px-3 py-2 ${urgency === u.key ? 'border-ink bg-ink text-white' : 'border-line bg-panel hover:bg-hover'}`}>
                  <input type="radio" name="urgency" value={u.key} checked={urgency === u.key} onChange={() => setUrgency(u.key)} className="sr-only" />
                  {u.label}
                </label>
              ))}
            </div>
          </fieldset>
          <Field label="Stručne, o čo ide">
            <Input value={subject} onChange={(e) => setSubject(e.target.value)} onBlur={lookForTip} maxLength={200} placeholder="Napríklad: kávovar hlási chybu E12" className="h-10 text-[15px]" />
          </Field>
          <Field label="Popis">
            <Textarea rows={6} value={body} onChange={(e) => setBody(e.target.value)} onBlur={lookForTip} placeholder="Čo sa deje, odkedy, čo ste už skúsili, kód chyby na displeji." />
          </Field>
          {tip && (
            <div className="rounded border border-ink bg-panel p-4" role="status">
              <h2 className="font-semibold">Možno pomôže náš návod: {tip.source?.title}</h2>
              <p className="mt-2 whitespace-pre-line leading-relaxed">{steps(tip.source?.body ?? tip.text)}</p>
              <p className="mt-3 text-[13px] text-muted">Ak to nepomohlo, hlásenie pokojne odošlite.</p>
            </div>
          )}
          <Field label="Telefón na spätné volanie">
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} className="h-10 text-[15px]" />
          </Field>
          <div>
            <Button kind="primary" type="submit" disabled={!ready || busy} className="h-10">
              Odoslať hlásenie
            </Button>
          </div>
        </div>
        <aside className="flex flex-col gap-4">
          <p className="hidden text-[13px] text-muted md:block">Keď vyplníte, o čo ide, pozrieme sa, či na to nemáme návod. Často sa to dá vyriešiť hneď.</p>
          <p className="text-[13px] text-muted">
            Zmluva {me.company.tier}: {me.company.promise}
          </p>
        </aside>
      </form>
    </>
  )
}

// ---- equipment -----------------------------------------------------------------------------
export function Equipment() {
  const list = usePortal<{ items: Device[] }>('/equipment')
  return (
    <>
      <Title sub="Zariadenia, ktoré u vás servisujeme. Pri poruche vyberte zariadenie a výrobné číslo doplníme za vás.">Zariadenia</Title>
      <Box>
        {!list.data ? (
          <Loading />
        ) : list.data.items.length === 0 ? (
          <Empty>Nemáme u vás evidované žiadne zariadenie.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {list.data.items.map((d) => (
              <li key={d.id} className="grid gap-x-6 gap-y-2 px-4 py-4 md:grid-cols-[1.4fr_1fr_1fr_250px] md:items-center">
                <div>
                  <div className="font-semibold">{d.model}</div>
                  <div className="text-[13px] text-muted">
                    {d.location}, výrobné číslo {d.serial}
                  </div>
                </div>
                <div className="text-[14px]">
                  <div className={d.in_warranty ? '' : 'text-muted'}>{d.in_warranty ? `V záruke do ${d.warranty_until}` : `Záruka skončila ${d.warranty_until}`}</div>
                  <div className="text-[13px] text-muted">inštalované {d.installed}</div>
                </div>
                <div className="text-[14px]">
                  <div className={d.service_soon ? 'font-semibold text-warn' : ''}>Prehliadka {d.next_service}</div>
                  <div className="text-[13px] text-muted">{d.last_service ? `posledná ${d.last_service}` : 'zatiaľ bez prehliadky'}</div>
                </div>
                <div className="flex items-center gap-3 md:justify-end">
                  {d.open_tickets > 0 && (
                    <a href="#/tickets" className="text-[13px] underline">
                      {d.open_tickets === 1 ? '1 otvorené hlásenie' : `${d.open_tickets} otvorené hlásenia`}
                    </a>
                  )}
                  <Button small onClick={() => go(`/new?eq=${d.id}`)}>
                    Nahlásiť poruchu
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Box>
    </>
  )
}

// ---- orders and invoices -------------------------------------------------------------------
export function Orders() {
  const list = usePortal<{ items: Order[] }>('/orders')
  const [ordering, setOrdering] = useState(false)
  const unpaid = list.data?.items.filter((o) => o.invoice && !o.invoice.paid) ?? []
  return (
    <>
      <Title
        sub="Spotrebný materiál a diely, ich doručenie a faktúry."
        action={
          !ordering && (
            <Button kind="primary" className="h-10" onClick={() => setOrdering(true)}>
              Objednať tovar
            </Button>
          )
        }
      >
        Objednávky a faktúry
      </Title>
      {ordering && <OrderForm onDone={() => setOrdering(false)} />}
      {unpaid.length > 0 && (
        <p className="mb-4">
          Nezaplatené faktúry: {unpaid.length}, spolu{' '}
          {money(
            unpaid.reduce((s, o) => s + o.total, 0),
            2,
          )}
          . {unpaid.some((o) => o.invoice?.overdue) && <span className="font-semibold text-alert">{unpaid.length === 1 ? 'Je po splatnosti.' : 'Niektoré sú po splatnosti.'}</span>} Platobné údaje sú
          na faktúre, ktorú vám posielame e-mailom.
        </p>
      )}
      <Box>
        {!list.data ? (
          <Loading />
        ) : list.data.items.length === 0 ? (
          <Empty>Zatiaľ žiadne objednávky.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-[14px]">
              <thead className="border-b border-line text-[13px] text-muted">
                <tr>
                  <th className="px-4 py-2 font-normal">Objednávka</th>
                  <th className="px-4 py-2 font-normal">Obsah</th>
                  <th className="whitespace-nowrap px-4 py-2 text-right font-normal">Suma s DPH</th>
                  <th className="px-4 py-2 font-normal">Stav</th>
                  <th className="px-4 py-2 font-normal">Faktúra</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {list.data.items.map((o) => (
                  <tr key={o.number}>
                    <td className="px-4 py-2.5 align-top">
                      <div className="whitespace-nowrap">{o.number}</div>
                      <div className="text-[13px] text-muted">{o.date}</div>
                    </td>
                    <td className="px-4 py-2.5 align-top">{o.summary}</td>
                    <td className="num whitespace-nowrap px-4 py-2.5 text-right align-top">{money(o.total, 2)}</td>
                    <td className="px-4 py-2.5 align-top">{o.status_text}</td>
                    <td className="px-4 py-2.5 align-top">
                      {o.invoice ? (
                        <>
                          <div>{o.invoice.number}</div>
                          <div className={`text-[13px] ${o.invoice.overdue ? 'font-semibold text-alert' : 'text-muted'}`}>
                            {o.invoice.paid ? `zaplatená ${o.invoice.paid_at}` : o.invoice.overdue ? `po splatnosti od ${o.invoice.due}` : `splatná ${o.invoice.due}`}
                          </div>
                        </>
                      ) : (
                        <span className="text-muted">ešte nie je</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Box>
    </>
  )
}

function OrderForm({ onDone }: { onDone: () => void }) {
  const cat = usePortal<{ items: { name: string; price: number }[] }>('/catalog')
  const [qty, setQty] = useState<Record<string, number>>({})
  const [busy, setBusy] = useState(false)
  const items = Object.entries(qty)
    .filter(([, q]) => q > 0)
    .map(([name, q]) => ({ name, qty: q }))
  const total = items.reduce((s, i) => s + i.qty * (cat.data?.items.find((c) => c.name === i.name)?.price ?? 0), 0)
  const send = async () => {
    setBusy(true)
    try {
      const o = await papi<{ number: string; total: number }>('/orders', { items })
      toast(`Objednávka ${o.number} je prijatá, ${money(o.total, 2)}`)
      reload()
      onDone()
    } catch (err) {
      toast((err as Error).message, true)
      setBusy(false)
    }
  }
  return (
    <div className="mb-6">
      <Box
        title="Objednávka tovaru"
        action={
          <Button small kind="ghost" onClick={onDone}>
            Zrušiť
          </Button>
        }
      >
        {!cat.data ? (
          <Loading />
        ) : (
          <>
            <ul className="divide-y divide-line">
              {cat.data.items.map((c) => (
                <li key={c.name} className="flex items-center justify-between gap-3 px-4 py-2">
                  <span>
                    <span className="block">{c.name}</span>
                    <span className="num block text-[13px] text-muted">{money(c.price, 2)} za kus</span>
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={50}
                    inputMode="numeric"
                    aria-label={`Počet kusov, ${c.name}`}
                    value={qty[c.name] ?? 0}
                    onChange={(e) => setQty({ ...qty, [c.name]: Math.max(0, Math.min(50, Number(e.target.value) || 0)) })}
                    className="num h-9 w-20 rounded border border-line bg-panel px-2 text-right outline-none focus:border-ink"
                  />
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3">
              <span className="num">
                Spolu s DPH: <span className="font-semibold">{money(total, 2)}</span>
              </span>
              <Button kind="primary" disabled={!items.length || busy} onClick={send}>
                Odoslať objednávku
              </Button>
            </div>
          </>
        )}
      </Box>
    </div>
  )
}

// ---- contract ------------------------------------------------------------------------------
export function Contracts({ me }: { me: Me }) {
  const list = usePortal<{ items: Contract[] }>('/contracts')
  return (
    <>
      <Title sub={`Servisná úroveň ${me.company.tier}. ${me.company.promise}`}>Zmluva</Title>
      <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <Box title="Servisné zmluvy">
          {!list.data ? (
            <Loading />
          ) : list.data.items.length === 0 ? (
            <Empty>Nemáte servisnú zmluvu. Opravy účtujeme podľa cenníka.</Empty>
          ) : (
            <ul className="divide-y divide-line">
              {list.data.items.map((k) => (
                <li key={k.number} className="flex flex-wrap items-baseline justify-between gap-3 px-4 py-3">
                  <span>
                    <span className="block font-semibold">{k.product}</span>
                    <span className="block text-[13px] text-muted">
                      {k.number}, od {k.start} do {k.end}
                    </span>
                  </span>
                  <span className="text-right">
                    <span className={`block ${k.status === 'expiring' ? 'font-semibold text-warn' : k.status === 'ended' ? 'text-muted' : ''}`}>{k.status_text}</span>
                    <span className="num block text-[13px] text-muted">{money(k.monthly, 2)} mesačne</span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Box>
        <Box title="Vaše údaje">
          <dl className="divide-y divide-line text-[14px]">
            <Row k="Firma">{me.company.name}</Row>
            <Row k="Adresa">{me.company.address}</Row>
            <Row k="IČO">{me.company.ico}</Row>
            <Row k="Kontakt">
              {me.contact.name}
              {me.contact.position ? `, ${me.contact.position}` : ''}
            </Row>
            <Row k="E-mail a telefón">
              {me.contact.email}
              <br />
              {me.contact.phone}
            </Row>
          </dl>
          <p className="border-t border-line px-4 py-3 text-[13px] text-muted">
            Zmenu údajov alebo zmluvy nám pošlite ako{' '}
            <a href="#/new" className="underline">
              hlásenie
            </a>
            .
          </p>
        </Box>
      </div>
    </>
  )
}

// ---- help ----------------------------------------------------------------------------------
export function Help() {
  const arts = usePortal<{ items: Article[] }>('/articles')
  const [q, setQ] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [busy, setBusy] = useState(false)
  const open = Number(hashQuery().get('a') ?? 0)
  const ask = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      setAnswer(await papi<Answer>('/ask', { question: q }))
    } catch (err) {
      toast((err as Error).message, true)
    } finally {
      setBusy(false)
    }
  }
  const byCat = new Map<string, Article[]>()
  arts.data?.items.forEach((a) => byCat.set(a.category, [...(byCat.get(a.category) ?? []), a]))
  return (
    <>
      <Title sub="Postupy, ktoré zvládnete sami. Odpovede sú len z týchto návodov.">Návody</Title>
      <form onSubmit={ask} className="flex flex-col gap-2 sm:flex-row">
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Napíšte otázku, napríklad: ako odvápniť kávovar" aria-label="Otázka" className="h-10 flex-1 text-[15px]" />
        <Button kind="primary" type="submit" disabled={busy || q.trim().length < 5} className="h-10">
          Hľadať odpoveď
        </Button>
      </form>
      {answer && (
        <div className="mt-4 rounded border border-line bg-panel p-4" role="status">
          {answer.source ? (
            <>
              <h2 className="font-semibold">{answer.source.title}</h2>
              <p className="mt-2 whitespace-pre-line leading-relaxed">{steps(answer.source.body)}</p>
              <p className="mt-3 text-[13px] text-muted">
                Nepomohlo to?{' '}
                <a href="#/new" className="underline">
                  Napíšte nám hlásenie
                </a>
                .
              </p>
            </>
          ) : (
            <>
              <p>{answer.text}</p>
              <Button className="mt-3" onClick={() => go('/new')}>
                Napísať hlásenie
              </Button>
            </>
          )}
        </div>
      )}
      <div className="mt-6 flex flex-col gap-6">
        {!arts.data ? (
          <Loading />
        ) : (
          [...byCat.entries()].map(([cat, list]) => (
            <section key={cat}>
              <h2 className="mb-2 font-semibold">{cat}</h2>
              <div className="divide-y divide-line rounded border border-line bg-panel">
                {list.map((a) => (
                  <details key={a.id} open={a.id === open} className="group">
                    <summary className="cursor-pointer list-none px-4 py-2.5 hover:bg-hover">
                      <span className="mr-2 inline-block text-muted transition-transform group-open:rotate-90" aria-hidden="true">
                        ›
                      </span>
                      {a.title}
                    </summary>
                    <p className="whitespace-pre-line px-4 pb-4 pl-8 leading-relaxed">{steps(a.body)}</p>
                  </details>
                ))}
              </div>
            </section>
          ))
        )}
      </div>
    </>
  )
}
