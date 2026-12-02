import { describe, expect, it } from 'vitest'

import { validateFile } from '@/features/documents/utils/upload'
import {
  changePasswordSchema,
  loginSchema,
  registerSchema,
} from '@/features/auth/validation/schemas'
import { toCsv } from '@/utils/csv'
import { formatBytes, formatMoney, humanize, initials, limitText } from '@/utils/format'

describe('csv export', () => {
  it('neutralises spreadsheet formulas and quotes special characters', () => {
    const csv = toCsv(
      ['a', 'b'],
      [
        ['=SUM(A1)', 'x,y'],
        ['+cmd', '-1'],
        ['@x', 'he said "hi"'],
      ],
    )
    expect(csv.split('\r\n')).toEqual([
      'a,b',
      `'=SUM(A1),"x,y"`,
      `'+cmd,'-1`,
      `'@x,"he said ""hi"""`,
    ])
  })

  it('writes empty cells for null and undefined', () => {
    expect(toCsv(['a', 'b', 'c'], [[null, undefined, 0]])).toBe('a,b,c\r\n,,0')
  })
})

describe('formatting', () => {
  it('formats sizes, labels and limits', () => {
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(0)).toBe('0 B')
    expect(humanize('PARTIALLY_REFUNDED')).toBe('Partially refunded')
    expect(limitText(null)).toBe('Unlimited')
    expect(initials('Ada Lovelace', 'a@b.c')).toBe('AL')
    expect(initials(null, 'sam@example.com')).toBe('SE')
  })

  it('displays server money without recomputing it', () => {
    expect(formatMoney('499.00', 'INR')).toContain('499')
    expect(formatMoney(null)).toBe('—')
  })
})

describe('document validation', () => {
  const file = (name: string, size: number) => new File([new Uint8Array(size)], name)

  it('accepts supported types within the plan limit', () => {
    expect(validateFile(file('report.pdf', 1024), 20)).toBeNull()
    expect(validateFile(file('notes.MD', 10), 20)).toBeNull()
  })

  it('rejects unsupported, empty and oversized files', () => {
    expect(validateFile(file('virus.exe', 10), 20)).toMatch(/unsupported type/)
    expect(validateFile(file('empty.txt', 0), 20)).toMatch(/empty/)
    expect(validateFile(file('big.pdf', 2 * 1024 * 1024), 1)).toMatch(/larger than 1 MB/)
  })

  it('never allows more than the server-wide ceiling', () => {
    expect(validateFile(file('huge.pdf', 51 * 1024 * 1024), 500)).toMatch(/larger than 50 MB/)
  })
})

describe('auth validation', () => {
  it('requires a valid email and password', () => {
    expect(loginSchema.safeParse({ email: 'nope', password: '' }).success).toBe(false)
    expect(loginSchema.safeParse({ email: 'a@b.co', password: 'x' }).success).toBe(true)
  })

  it('enforces the backend password rules and confirmation', () => {
    const short = registerSchema.safeParse({
      email: 'a@b.co',
      password: 'short',
      confirmPassword: 'short',
    })
    expect(short.success).toBe(false)
    const mismatch = registerSchema.safeParse({
      email: 'a@b.co',
      password: 'longenough1',
      confirmPassword: 'different1',
    })
    expect(mismatch.success).toBe(false)
    expect(mismatch.error?.issues[0]?.path).toEqual(['confirmPassword'])
  })

  it('refuses reusing the current password', () => {
    const result = changePasswordSchema.safeParse({
      currentPassword: 'samepassword',
      newPassword: 'samepassword',
      confirmPassword: 'samepassword',
    })
    expect(result.success).toBe(false)
  })
})
