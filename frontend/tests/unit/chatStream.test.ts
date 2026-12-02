import { CombinedGraphQLErrors } from '@apollo/client'
import { describe, expect, it } from 'vitest'

import { isReplayedRequest } from '@/features/chat/hooks/useChatStream'

function graphqlError(extensions: Record<string, unknown>) {
  return new CombinedGraphQLErrors({
    errors: [{ message: 'This request was already submitted', extensions }],
  })
}

describe('isReplayedRequest', () => {
  it('recognises the duplicate clientRequestId conflict sent after a resubscribe', () => {
    const error = graphqlError({
      code: 'CONFLICT',
      details: { message_id: 'b9c1', role: 'user', status: 'completed' },
    })
    expect(isReplayedRequest(error)).toBe(true)
  })

  it('ignores other conflicts and other error codes', () => {
    expect(isReplayedRequest(graphqlError({ code: 'CONFLICT' }))).toBe(false)
    expect(isReplayedRequest(graphqlError({ code: 'RATE_LIMITED' }))).toBe(false)
    expect(isReplayedRequest(new Error('socket closed'))).toBe(false)
  })
})
