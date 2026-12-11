import { describe, expect, it } from 'vitest'
import { smsInfo, stripDiacritics } from './smsinfo'
import { ago, duration } from './format'

describe('smsInfo', () => {
  it('counts plain text as GSM-7, 160 per segment', () => {
    expect(smsInfo('a'.repeat(160))).toMatchObject({ encoding: 'GSM-7', segments: 1 })
    expect(smsInfo('a'.repeat(161)).segments).toBe(2)
  })
  it('switches to UCS-2 for Slovak diacritics', () => {
    expect(smsInfo('Ďakujeme').encoding).toBe('UCS-2')
    expect(smsInfo('č'.repeat(71)).segments).toBe(2)
  })
  it('counts the euro sign as two units', () => {
    expect(smsInfo('€'.repeat(80)).segments).toBe(1)
    expect(smsInfo('€'.repeat(81)).segments).toBe(2)
  })
  it('stripping diacritics brings text back to GSM-7', () => {
    expect(smsInfo(stripDiacritics('Ďakujeme, technik príde zajtra')).encoding).toBe('GSM-7')
  })
})

describe('format', () => {
  const now = new Date('2026-12-11T14:00:00')
  it('ago', () => {
    expect(ago('2026-12-11T13:50:00', now)).toBe('pred 10 min')
    expect(ago('2026-12-11T09:05:00', now)).toBe('dnes 09:05')
    expect(ago('2026-12-10T16:30:00', now)).toBe('včera 16:30')
  })
  it('duration', () => {
    expect(duration(45)).toBe('45 min')
    expect(duration(135)).toBe('2 h 15 min')
    expect(duration(-40)).toBe('-40 min')
    expect(duration(3000)).toBe('2 d 2 h')
  })
})
