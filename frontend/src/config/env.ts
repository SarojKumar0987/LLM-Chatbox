/** Public runtime configuration (VITE_* variables are compiled into the bundle; never
 * put secrets in them). Empty URLs mean "same origin": in development the Vite dev
 * server proxies /graphql, /api and /health to the backend. */
function trimSlash(value: string): string {
  return value.replace(/\/+$/, '')
}

const apiUrl = trimSlash(import.meta.env.VITE_API_URL ?? '')

function wsUrlFor(httpUrl: string): string {
  if (httpUrl.startsWith('http')) return httpUrl.replace(/^http/, 'ws')
  const { protocol, host } = window.location
  return `${protocol === 'https:' ? 'wss' : 'ws'}://${host}${httpUrl}`
}

const graphqlUrl = trimSlash(import.meta.env.VITE_GRAPHQL_URL || `${apiUrl}/graphql`)

export const env = {
  appName: import.meta.env.VITE_APP_NAME || 'LLM Chatbox',
  apiUrl,
  graphqlUrl,
  graphqlWsUrl: trimSlash(import.meta.env.VITE_GRAPHQL_WS_URL || '') || wsUrlFor(graphqlUrl),
  restUrl: `${apiUrl}/api`,
  // Google Sign-In: the public OAuth Web client ID (empty hides the Google button).
  googleClientId: (import.meta.env.VITE_GOOGLE_CLIENT_ID ?? '').trim(),
  isDev: import.meta.env.DEV,
} as const
