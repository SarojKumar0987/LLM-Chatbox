import { CombinedGraphQLErrors, ServerError } from '@apollo/client'
import { OperationTypeNode } from 'graphql'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { isRetryableFailure } from '@/graphql/client'
import { fetchWithTimeout } from '@/graphql/session'

const { QUERY, MUTATION } = OperationTypeNode

function serverError(status: number) {
  return new ServerError('failed', { response: new Response('', { status }), bodyText: '' })
}

describe('retry policy', () => {
  it('retries transport failures of queries', () => {
    expect(isRetryableFailure(new TypeError('Failed to fetch'), QUERY)).toBe(true)
    expect(isRetryableFailure(new DOMException('slow', 'TimeoutError'), QUERY)).toBe(true)
    expect(isRetryableFailure(serverError(503), QUERY)).toBe(true)
  })

  it('never retries mutations, client errors, server bugs or GraphQL errors', () => {
    expect(isRetryableFailure(new TypeError('Failed to fetch'), MUTATION)).toBe(false)
    expect(isRetryableFailure(serverError(400), QUERY)).toBe(false)
    expect(isRetryableFailure(serverError(500), QUERY)).toBe(false)
    expect(isRetryableFailure(new DOMException('cancelled', 'AbortError'), QUERY)).toBe(false)
    const graphQLErrors = new CombinedGraphQLErrors({
      errors: [{ message: 'nope', extensions: { code: 'FORBIDDEN' } }],
    })
    expect(isRetryableFailure(graphQLErrors, QUERY)).toBe(false)
  })
})

describe('fetchWithTimeout', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('passes a signal that follows the caller abort', async () => {
    const seen: AbortSignal[] = []
    vi.stubGlobal('fetch', (_: unknown, init: RequestInit) => {
      seen.push(init.signal!)
      return Promise.resolve(new Response('{}'))
    })
    const caller = new AbortController()
    await fetchWithTimeout('/graphql', { signal: caller.signal })
    expect(seen[0]!.aborted).toBe(false)
    caller.abort()
    expect(seen[0]!.aborted).toBe(true)
  })
})
