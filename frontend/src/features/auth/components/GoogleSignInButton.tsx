import { useEffect, useRef, useState } from 'react'

import { Spinner } from '@/components/common/Loader'
import { env } from '@/config/env'
import { useTheme } from '@/hooks/useTheme'

interface GoogleCredentialResponse {
  credential?: string
}

interface GoogleAccountsId {
  initialize: (options: {
    client_id: string
    callback: (response: GoogleCredentialResponse) => void
    ux_mode?: 'popup' | 'redirect'
    auto_select?: boolean
    cancel_on_tap_outside?: boolean
    context?: 'signin' | 'signup' | 'use'
  }) => void
  renderButton: (parent: HTMLElement, options: Record<string, unknown>) => void
}

declare global {
  interface Window {
    google?: { accounts: { id: GoogleAccountsId } }
  }
}

const GIS_SCRIPT = 'https://accounts.google.com/gsi/client'
let gisLoading: Promise<GoogleAccountsId> | null = null

/** Loads Google Identity Services once per page. */
function loadGoogleIdentity(): Promise<GoogleAccountsId> {
  if (window.google?.accounts?.id) return Promise.resolve(window.google.accounts.id)
  gisLoading ??= new Promise<GoogleAccountsId>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = GIS_SCRIPT
    script.async = true
    script.defer = true
    script.onload = () =>
      window.google?.accounts?.id
        ? resolve(window.google.accounts.id)
        : reject(new Error('Google sign-in is unavailable'))
    script.onerror = () => {
      gisLoading = null
      reject(new Error('Could not load Google sign-in. Check your connection.'))
    }
    document.head.appendChild(script)
  })
  return gisLoading
}

/** Google's own "Sign in with Google" button (Google Identity Services, ID-token flow).
 * The ID token goes to the backend, which verifies it; nothing from Google is trusted
 * here. Renders nothing when VITE_GOOGLE_CLIENT_ID isn't set. */
export function GoogleSignInButton({
  mode,
  shape = 'pill',
  onCredential,
  onError,
  disabled = false,
}: {
  mode: 'signin' | 'signup'
  shape?: 'rectangular' | 'pill'
  onCredential: (idToken: string) => Promise<void>
  onError: (message: string) => void
  disabled?: boolean
}) {
  const container = useRef<HTMLDivElement>(null)
  const { resolved } = useTheme()
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [scale, setScale] = useState({ x: 1, y: 1 })
  // The latest handlers, so Google's callback (registered once) never calls stale ones.
  const handlers = useRef({ onCredential, onError })
  useEffect(() => {
    handlers.current = { onCredential, onError }
  }, [onCredential, onError])

  useEffect(() => {
    if (!env.googleClientId) return
    let cancelled = false
    loadGoogleIdentity()
      .then((google) => {
        if (cancelled || !container.current) return
        google.initialize({
          client_id: env.googleClientId,
          ux_mode: 'popup',
          auto_select: false,
          cancel_on_tap_outside: true,
          context: mode,
          callback: (response) => {
            if (!response.credential) {
              handlers.current.onError('Google sign-in was cancelled')
              return
            }
            setBusy(true)
            handlers.current.onCredential(response.credential).finally(() => setBusy(false))
          },
        })
        const width = Math.min(Math.max(container.current.offsetWidth, 200), 400)
        container.current.replaceChildren()
        google.renderButton(container.current, {
          type: 'standard',
          theme: resolved === 'dark' ? 'filled_black' : 'outline',
          size: 'large',
          text: mode === 'signup' ? 'signup_with' : 'signin_with',
          shape,
          logo_alignment: 'center',
          width,
        })
        // Google's button tops out at 400x40px; stretch it to cover the whole pill.
        const { offsetWidth: w, offsetHeight: h } = container.current
        setScale({ x: Math.max(1, w / width), y: Math.max(1, h / 40) })
        setLoading(false)
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setLoading(false)
        handlers.current.onError(
          error instanceof Error ? error.message : 'Google sign-in is unavailable',
        )
      })
    return () => {
      cancelled = true
    }
  }, [mode, resolved, shape])

  if (!env.googleClientId) return null
  const inactive = disabled || busy || loading
  return (
    <div className="group relative h-14 w-full" aria-busy={loading || busy}>
      {/* What people see: a pill matching the email field. */}
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute inset-0 flex items-center justify-center gap-3 rounded-full border border-border bg-background text-base font-semibold text-foreground transition-colors group-hover:bg-muted group-focus-within:ring-2 group-focus-within:ring-ring/40 ${inactive ? 'opacity-60' : ''}`}
      >
        {loading || busy ? (
          <Spinner label={busy ? 'Signing in with Google' : 'Loading Google sign-in'} />
        ) : (
          <GoogleLogo />
        )}
        {mode === 'signup' ? 'Sign up with Google' : 'Continue with Google'}
      </div>
      {/* What gets clicked: Google's own button, invisible and stretched over the pill. */}
      <div
        ref={container}
        data-testid="google-signin"
        style={{ transform: `scale(${scale.x}, ${scale.y})` }}
        className={`absolute inset-0 flex items-center justify-center opacity-0 ${inactive ? 'pointer-events-none' : ''}`}
      />
    </div>
  )
}

function GoogleLogo() {
  return (
    <svg viewBox="0 0 48 48" className="size-5 shrink-0" aria-hidden="true">
      <path
        fill="#FFC107"
        d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"
      />
      <path
        fill="#FF3D00"
        d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"
      />
      <path
        fill="#4CAF50"
        d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"
      />
      <path
        fill="#1976D2"
        d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"
      />
    </svg>
  )
}

/** "or" between the Google button and the email/password form. */
export function AuthDivider() {
  if (!env.googleClientId) return null
  return (
    <div className="flex items-center gap-3 text-xs uppercase text-muted-foreground">
      <span className="h-px flex-1 bg-border" />
      or
      <span className="h-px flex-1 bg-border" />
    </div>
  )
}
