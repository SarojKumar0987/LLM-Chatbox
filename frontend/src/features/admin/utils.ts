import { toast } from 'sonner'

import { errorMessage } from '@/utils/errors'

export async function runAction(
  action: () => Promise<unknown>,
  success?: string,
): Promise<boolean> {
  try {
    await action()
    if (success) toast.success(success)
    return true
  } catch (error) {
    toast.error(errorMessage(error))
    return false
  }
}

export function orNull(value: string): string | null {
  const v = value.trim()
  return v ? v : null
}

export function orNullInt(value: string): number | null {
  const v = value.trim()
  if (!v) return null
  const n = Number(v)
  return Number.isFinite(n) ? Math.trunc(n) : null
}
