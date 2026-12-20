import { describe, expect, it } from 'vitest'
import { formatBDT, formatDateTime, formatMinutes, formatTime } from '@/lib/format'

describe('formatBDT', () => {
  it('prefixes the taka sign and groups digits', () => {
    expect(formatBDT(4172)).toBe('৳4,172')
    expect(formatBDT(0)).toBe('৳0')
  })

  it('uses Bangla digits in Bangla mode', () => {
    expect(formatBDT(4172, 'bn')).toBe('৳৪,১৭২')
  })

  it('keeps the sign outside the symbol for negatives', () => {
    expect(formatBDT(-228)).toBe('-৳228')
  })

  it('refuses fractional money: all amounts are whole taka', () => {
    expect(() => formatBDT(10.5)).toThrow(RangeError)
    expect(() => formatBDT(Number.NaN)).toThrow(RangeError)
  })
})

describe('Asia/Dhaka time', () => {
  it('converts UTC to Dhaka time (UTC+6)', () => {
    expect(formatTime('2026-12-13T14:30:00Z')).toBe('8:30 PM')
  })

  it('rolls over to the next calendar day in Dhaka', () => {
    expect(formatDateTime('2026-12-13T20:30:00Z')).toContain('Dec 14, 2026')
  })
})

describe('formatMinutes', () => {
  it.each([
    [0, '0m'],
    [42, '42m'],
    [60, '1h 00m'],
    [65, '1h 05m'],
    [605, '10h 05m'],
  ])('%i minutes -> %s', (minutes, expected) => {
    expect(formatMinutes(minutes)).toBe(expected)
  })
})
