import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Button, Field, Input, Loading, Toasts, go, useRoute } from '../ui'
import { papi, reload, usePortal, type Me } from './api'
import { Contracts, Equipment, Help, Home, NewTicket, Orders, TicketView, Tickets } from './pages'

const NAV: [string, string][] = [
  ['', 'Prehľad'],
  ['tickets', 'Hlásenia'],
  ['equipment', 'Zariadenia'],
  ['orders', 'Objednávky'],
  ['contract', 'Zmluva'],
  ['help', 'Návody'],
]

export default function Portal() {
  const route = useRoute()
  const me = usePortal<Me>('/me')
  if (route[0] === 'login' && route[1]) return <UseLink token={route[1]} />
  if (me.error?.status === 401) return <Login />
  if (!me.data) return <Loading />
  return <Shell me={me.data} route={route} />
}

function Logo() {
  return (
    <a href="#/" className="flex items-center gap-2.5">
      <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="6" fill="#161616" />
        <path d="M9 9l7 15 7-15" stroke="#fff" strokeWidth="3" fill="none" strokeLinejoin="round" />
      </svg>
      <span className="leading-tight">
        <span className="block font-semibold">Vektra Servis</span>
        <span className="block text-[13px] text-muted">Zákaznícky portál</span>
      </span>
    </a>
  )
}

function Shell({ me, route }: { me: Me; route: string[] }) {
  const here = route[0] ?? ''
  const out = async () => {
    await papi('/logout', {})
    reload()
  }
  return (
    <div className="min-h-full text-[15px]">
      <header className="border-b border-line bg-panel">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Logo />
          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <div className="font-semibold">{me.company.name}</div>
              <div className="text-[13px] text-muted">{me.contact.name}</div>
            </div>
            <Button small onClick={out}>
              Odhlásiť
            </Button>
          </div>
        </div>
        <nav className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-2" aria-label="Portál">
          {NAV.map(([to, label]) => {
            const active = here === to || (to === 'tickets' && (here === 'new' || here === 'ticket'))
            return (
              <a
                key={to}
                href={`#/${to}`}
                aria-current={active ? 'page' : undefined}
                className={`whitespace-nowrap border-b-2 px-3 py-2.5 ${active ? 'border-ink font-semibold' : 'border-transparent text-muted hover:text-ink'}`}
              >
                {label}
              </a>
            )
          })}
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Page me={me} route={route} />
      </main>
      <footer className="mx-auto max-w-5xl px-4 pb-8 text-[13px] text-muted">
        Ukážková aplikácia. Firmy, ľudia aj čísla sú vymyslené, nič sa skutočne neodosiela. Pri havárii volajte +421 2 3300 4400, linka 3.
      </footer>
      <Toasts />
    </div>
  )
}

function Page({ me, route }: { me: Me; route: string[] }) {
  switch (route[0] ?? '') {
    case '':
      return <Home me={me} />
    case 'tickets':
      return <Tickets />
    case 'ticket':
      return <TicketView number={route[1] ?? ''} />
    case 'new':
      return <NewTicket me={me} />
    case 'equipment':
      return <Equipment />
    case 'orders':
      return <Orders />
    case 'contract':
      return <Contracts me={me} />
    case 'help':
      return <Help />
    default:
      return <Home me={me} />
  }
}

// ---- sign-in -------------------------------------------------------------------------------
function Narrow({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-full px-4 py-10 text-[15px]">
      <div className="mx-auto max-w-md">
        <div className="mb-8">
          <Logo />
        </div>
        {children}
      </div>
      <Toasts />
    </div>
  )
}

type LoginOut = { message: string; demo_link?: string; demo_inbox?: string }
type Account = { email: string; name: string; company: string }

function Login() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState<LoginOut | null>(null)
  const [busy, setBusy] = useState(false)
  const [accounts, setAccounts] = useState<Account[]>([])
  useEffect(() => {
    papi<Account[]>('/demo-accounts')
      .then(setAccounts)
      .catch(() => setAccounts([]))
  }, [])
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      setSent(await papi<LoginOut>('/login', { email }))
    } catch (err) {
      setSent({ message: (err as Error).message })
    } finally {
      setBusy(false)
    }
  }
  return (
    <Narrow>
      <h1 className="text-2xl font-semibold">Prihlásenie</h1>
      <p className="mt-2 text-muted">Zadajte e-mail, ktorý u nás máte vedený ako kontakt. Pošleme vám odkaz, cez ktorý sa prihlásite bez hesla.</p>
      <form onSubmit={submit} className="mt-6 flex flex-col gap-3">
        <Field label="E-mail">
          <Input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className="h-10 text-[15px]" />
        </Field>
        <Button kind="primary" type="submit" disabled={busy || !email} className="h-10">
          Poslať odkaz na prihlásenie
        </Button>
      </form>
      {sent && (
        <div className="mt-5 rounded border border-line bg-panel p-4" role="status">
          <p>{sent.message}</p>
          {sent.demo_link && (
            <p className="mt-2">
              Ukážka bez poštového servera:{' '}
              <a className="font-semibold underline" href={sent.demo_link}>
                otvoriť odkaz z e-mailu
              </a>
            </p>
          )}
          {sent.demo_inbox && (
            <p className="mt-2 text-muted">
              V ukážke e-mail zachytí Mailpit:{' '}
              <a className="underline" href={sent.demo_inbox} target="_blank" rel="noreferrer">
                {sent.demo_inbox}
              </a>
            </p>
          )}
        </div>
      )}
      {accounts.length > 0 && (
        <div className="mt-10">
          <h2 className="font-semibold">Ukážkové kontakty</h2>
          <p className="mt-1 text-[13px] text-muted">Vymyslení zákazníci, na ktorých sa dá portál vyskúšať. Skutočný portál tento zoznam nemá.</p>
          <ul className="mt-3 divide-y divide-line rounded border border-line bg-panel">
            {accounts.map((a) => (
              <li key={a.email}>
                <button type="button" onClick={() => setEmail(a.email)} className="w-full px-4 py-2.5 text-left hover:bg-hover">
                  <span className="block">{a.company}</span>
                  <span className="block text-[13px] text-muted">
                    {a.name}, {a.email}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Narrow>
  )
}

function UseLink({ token }: { token: string }) {
  const [error, setError] = useState('')
  useEffect(() => {
    papi('/session', { token })
      .then(() => {
        go('/')
        reload()
      })
      .catch((e: Error) => setError(e.message))
  }, [token])
  return (
    <Narrow>
      {error ? (
        <>
          <h1 className="text-2xl font-semibold">Odkaz neplatí</h1>
          <p className="mt-2 text-muted">{error}</p>
          <Button kind="primary" className="mt-6 h-10" onClick={() => go('/')}>
            Vyžiadať nový odkaz
          </Button>
        </>
      ) : (
        <p className="text-muted">Prihlasujem…</p>
      )}
    </Narrow>
  )
}
