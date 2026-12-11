// Same rules as backend/src/crm/sms.py, so the counter in the composer matches the gateway.
const GSM7 =
  '@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !"#¤%&\'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà'
const EXT = '^{}\\[~]|€'
export const PRICE_PER_SEGMENT = 0.045

export function smsInfo(text: string) {
  const chars = [...text]
  const gsm = chars.every((c) => GSM7.includes(c) || EXT.includes(c))
  const units = gsm ? chars.reduce((a, c) => a + (EXT.includes(c) ? 2 : 1), 0) : text.length
  const single = gsm ? 160 : 70
  const multi = gsm ? 153 : 67
  const segments = units === 0 ? 1 : units <= single ? 1 : Math.ceil(units / multi)
  const limit = segments === 1 ? single : segments * multi
  return { encoding: gsm ? 'GSM-7' : 'UCS-2', units, segments, left: limit - units, price: segments * PRICE_PER_SEGMENT }
}

/** Replace diacritics so the message fits GSM-7 (160 characters instead of 70). */
export function stripDiacritics(text: string): string {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '')
}
