export const STATUS: Record<string, string> = {
  new: 'Nový',
  open: 'Otvorený',
  pending: 'Čaká na zákazníka',
  on_hold: 'Pozastavený',
  resolved: 'Vyriešený',
  closed: 'Uzavretý',
}
export const STATUSES = Object.keys(STATUS)
export const OPEN = ['new', 'open', 'pending', 'on_hold']

export const PRIORITY: Record<string, string> = { low: 'Nízka', normal: 'Normálna', high: 'Vysoká', urgent: 'Urgentná' }
export const PRIORITIES = Object.keys(PRIORITY)

export const CHANNEL: Record<string, string> = { email: 'E-mail', phone: 'Telefón', web: 'Web', sms: 'SMS', chat: 'Chat', portal: 'Portál' }

export const SLA: Record<string, string> = {
  ok: 'V termíne',
  at_risk: 'Blíži sa termín',
  breached: 'Porušené',
  paused: 'Pozastavené',
  met: 'Splnené',
}

export const ROLE: Record<string, string> = {
  agent: 'Agent',
  supervisor: 'Vedúci tímu',
  manager: 'Manažér',
  admin: 'Administrátor',
}

export const TIER: Record<string, string> = { standard: 'Standard', business: 'Business', premium: 'Premium' }

export const STAGE: Record<string, string> = {
  lead: 'Príležitosť',
  qualified: 'Overený záujem',
  proposal: 'Ponuka',
  negotiation: 'Rokovanie',
  won: 'Vyhraté',
  lost: 'Prehraté',
}

export const OUTCOME: Record<string, string> = {
  answered: 'Prijatý',
  missed: 'Zmeškaný',
  no_answer: 'Nedvíha',
  voicemail: 'Hlasová schránka',
  busy: 'Obsadené',
  callback: 'Spätné volanie',
}

export const SMS_STATUS: Record<string, string> = {
  queued: 'Vo fronte',
  sent: 'Odoslaná',
  delivered: 'Doručená',
  failed: 'Nedoručená',
  received: 'Prijatá',
}

export const TASK_KIND: Record<string, string> = {
  call: 'Hovor',
  email: 'E-mail',
  meeting: 'Stretnutie',
  todo: 'Úloha',
  follow_up: 'Pripomenutie',
}

export const CONTRACT: Record<string, string> = { active: 'Aktívna', expiring: 'Končí čoskoro', ended: 'Ukončená' }
export const ORDER: Record<string, string> = {
  new: 'Nová',
  shipped: 'Odoslaná',
  delivered: 'Doručená',
  invoiced: 'Vyfakturovaná',
  returned: 'Vrátená',
}
