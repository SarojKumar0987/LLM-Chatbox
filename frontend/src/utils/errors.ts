import { CombinedGraphQLErrors } from '@apollo/client'

import { GraphQLRequestError } from '@/graphql/session'

/** A user-facing message for any GraphQL / network error (server messages are already
 * written for users; internal errors are masked by the backend). */
export function errorMessage(error: unknown, fallback = 'Something went wrong'): string {
  if (CombinedGraphQLErrors.is(error)) return error.errors[0]?.message ?? fallback
  if (error instanceof GraphQLRequestError) return error.message
  if (error instanceof Error && error.message) return error.message
  return fallback
}

export function fieldErrors(error: unknown): Record<string, string> {
  if (!CombinedGraphQLErrors.is(error)) return {}
  const details = error.errors[0]?.extensions?.details
  if (!Array.isArray(details)) return {}
  const result: Record<string, string> = {}
  for (const item of details as { field?: unknown; message?: unknown }[]) {
    if (typeof item.field === 'string' && typeof item.message === 'string') {
      result[item.field] = item.message
    }
  }
  return result
}
