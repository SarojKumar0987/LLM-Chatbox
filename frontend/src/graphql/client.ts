import {
  ApolloClient,
  ApolloLink,
  CombinedGraphQLErrors,
  HttpLink,
  InMemoryCache,
  ServerError,
} from '@apollo/client'
import { SetContextLink } from '@apollo/client/link/context'
import { ErrorLink } from '@apollo/client/link/error'
import { RetryLink } from '@apollo/client/link/retry'
import { GraphQLWsLink } from '@apollo/client/link/subscriptions'
import { getMainDefinition } from '@apollo/client/utilities'
import { createClient, type Client } from 'graphql-ws'
import { OperationTypeNode } from 'graphql'
import { from, switchMap } from 'rxjs'
import { toast } from 'sonner'

import { env } from '@/config/env'
import {
  fetchWithTimeout,
  getAccessToken,
  refreshAccessToken,
  syncCurrentUser,
} from '@/graphql/session'
import { useAuthStore } from '@/stores/authStore'
import { useChatStore } from '@/stores/chatStore'

const PUBLIC_OPERATIONS = new Set([
  'Login',
  'Register',
  'RefreshToken',
  'ForgotPassword',
  'ResetPassword',
  'VerifyEmail',
  'Plans',
  'Models',
])

function createWsClient(): Client {
  return createClient({
    url: env.graphqlWsUrl,
    lazy: true,
    // Fresh token on every (re)connect; the server rejects the connection without one.
    connectionParams: async () => {
      const token = await getAccessToken()
      return token ? { Authorization: `Bearer ${token}` } : {}
    },
    retryAttempts: 8,
    shouldRetry: () => true,
    retryWait: async (retries) => {
      const delay = Math.min(1000 * 2 ** retries, 15_000) + Math.random() * 500
      await new Promise((resolve) => setTimeout(resolve, delay))
    },
  })
}

let wsClient = createWsClient()

const wsLink = new ApolloLink((operation) => new GraphQLWsLink(wsClient).request(operation))

export function restartWebSocket(): void {
  void wsClient.dispose()
  wsClient = createWsClient()
}

const authLink = new SetContextLink(async (prevContext, operation) => {
  if (operation.operationName && PUBLIC_OPERATIONS.has(operation.operationName)) {
    const token = useAuthStore.getState().accessToken
    return token ? { headers: { ...prevContext.headers, Authorization: `Bearer ${token}` } } : {}
  }
  const token = await getAccessToken()
  return token ? { headers: { ...prevContext.headers, Authorization: `Bearer ${token}` } } : {}
})

function isUnauthenticated(error: unknown): boolean {
  if (CombinedGraphQLErrors.is(error)) {
    return error.errors.some((e) => e.extensions?.code === 'UNAUTHENTICATED')
  }
  return ServerError.is(error) && error.statusCode === 401
}

const errorLink = new ErrorLink(({ error, operation, forward }) => {
  const name = operation.operationName ?? ''
  const context = operation.getContext() as { retriedAfterRefresh?: boolean }
  if (isUnauthenticated(error) && !PUBLIC_OPERATIONS.has(name) && !context.retriedAfterRefresh) {
    // One retry with a refreshed token; the shared refresh means a burst of expired
    // requests triggers a single refresh.
    return from(refreshAccessToken()).pipe(
      switchMap((token) => {
        if (!token) {
          useAuthStore.getState().markAnonymous(true)
          throw error
        }
        operation.setContext({
          retriedAfterRefresh: true,
          headers: { ...operation.getContext().headers, Authorization: `Bearer ${token}` },
        })
        return forward(operation)
      }),
    )
  }
  if (CombinedGraphQLErrors.is(error)) {
    const limited = error.errors.find((e) => e.extensions?.code === 'RATE_LIMITED')
    if (limited) toast.error(limited.message, { id: 'rate-limited' })
    // The user's role may have changed since sign-in: reload it so the navigation and
    // hidden actions match what the backend now allows.
    if (error.errors.some((e) => e.extensions?.code === 'FORBIDDEN')) syncCurrentUser()
    return
  }
  toast.error('Could not reach the server. Check your connection and try again.', {
    id: 'network-error',
  })
  return
})

const httpLink = new HttpLink({ uri: env.graphqlUrl, fetch: fetchWithTimeout })

/** Transient transport failures (offline, timeout, 502-504 while the backend restarts) are
 * retried for queries only: mutations aren't idempotent, and GraphQL errors (validation,
 * permissions, limits) never reach this link as errors. */
export function isRetryableFailure(error: unknown, kind: OperationTypeNode | undefined): boolean {
  if (kind !== OperationTypeNode.QUERY) return false
  if (ServerError.is(error)) return [502, 503, 504].includes(error.statusCode)
  if (CombinedGraphQLErrors.is(error)) return false
  return (
    error instanceof TypeError || (error instanceof DOMException && error.name === 'TimeoutError')
  )
}

const retryLink = new RetryLink({
  delay: { initial: 500, max: 4000, jitter: true },
  attempts: {
    max: 3,
    retryIf: (error, operation) => isRetryableFailure(error, operation.operationType),
  },
})

const link = ApolloLink.split(
  ({ query }) => {
    const definition = getMainDefinition(query)
    return (
      definition.kind === 'OperationDefinition' &&
      definition.operation === OperationTypeNode.SUBSCRIPTION
    )
  },
  wsLink,
  ApolloLink.from([errorLink, retryLink, authLink, httpLink]),
)

export const apolloClient = new ApolloClient({
  link,
  cache: new InMemoryCache({
    typePolicies: {
      Query: {
        fields: {
          conversations: { keyArgs: ['q', 'archived', 'pinned', 'all', 'offset', 'limit'] },
        },
      },
      Entitlements: { keyFields: [] },
      RemainingLimits: { keyFields: false },
      UsageSummary: { keyFields: false },
      BillingProfile: { keyFields: [] },
    },
  }),
  defaultOptions: {
    watchQuery: { fetchPolicy: 'cache-and-network', nextFetchPolicy: 'cache-first' },
  },
})

export async function clearPrivateData(): Promise<void> {
  restartWebSocket()
  useChatStore.getState().clearAll()
  await apolloClient.clearStore()
}
