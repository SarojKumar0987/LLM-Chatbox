import { expect, test, type Page } from '@playwright/test'

/** GraphQL is answered in the browser (no backend needed). Fixtures are keyed by
 * operation name and follow the backend schema. */
const user = {
  id: '00000000-0000-0000-0000-000000000001',
  email: 'ada@example.com',
  fullName: 'Ada Lovelace',
  isActive: true,
  isVerified: true,
  role: 'user',
  permissions: [],
  lastLoginAt: null,
  createdAt: '2026-01-01T00:00:00Z',
  __typename: 'Me',
}

const remaining = {
  __typename: 'RemainingLimits',
  messagesLeftToday: 42,
  tokensLeftToday: 100000,
  tokensLeftThisPeriod: 1000000,
  costLeftThisPeriod: null,
  requestsPerMinute: 30,
  resetsAt: '2026-12-02T00:00:00Z',
  periodResetsAt: '2027-01-01T00:00:00Z',
}

const fixtures: Record<string, unknown> = {
  Login: { login: { accessToken: 'access', refreshToken: 'refresh', expiresIn: 1800 } },
  RefreshToken: {
    refreshToken: { accessToken: 'access-2', refreshToken: 'refresh-2', expiresIn: 1800 },
  },
  Me: { me: user },
  Models: {
    models: [
      {
        __typename: 'LLMModel',
        id: 'm1',
        provider: 'anthropic',
        name: 'claude-sonnet-5-5',
        displayName: 'Claude Sonnet 5.5',
        contextWindow: 200000,
        maxOutputTokens: 64000,
        supportsVision: true,
        isDefault: true,
        available: true,
      },
      {
        __typename: 'LLMModel',
        id: 'm2',
        provider: 'openai',
        name: 'gpt-x',
        displayName: 'GPT X',
        contextWindow: 128000,
        maxOutputTokens: 16000,
        supportsVision: false,
        isDefault: false,
        available: false,
      },
    ],
  },
  Conversations: {
    conversations: {
      __typename: 'ConversationPage',
      total: 1,
      hasMore: false,
      items: [
        {
          __typename: 'Conversation',
          id: 'c1',
          title: 'Trip to Kyoto',
          modelId: 'm1',
          systemPrompt: null,
          isArchived: false,
          isPinned: false,
          pinnedAt: null,
          activeMessageId: null,
          lastMessageAt: new Date().toISOString(),
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
          model: {
            __typename: 'ModelSummary',
            id: 'm1',
            provider: 'anthropic',
            name: 'claude-sonnet-5-5',
            displayName: 'Claude Sonnet 5.5',
          },
        },
      ],
    },
  },
  Entitlements: {
    entitlements: {
      __typename: 'Entitlements',
      planCode: 'free',
      planName: 'Free',
      subscriptionStatus: 'ACTIVE',
      accessEndsAt: null,
      allowedModelIds: ['m1'],
      ragEnabled: false,
      documentUploadEnabled: false,
      maxDocuments: 0,
      maxFileSizeMb: 0,
      dailyMessageLimit: 50,
      dailyTokenLimit: null,
      monthlyTokenLimit: null,
      monthlyCostLimit: null,
      remaining,
    },
  },
  RemainingLimits: { remainingLimits: remaining },
  UnreadCount: { notifications: { __typename: 'NotificationPage', total: 2 } },
}

async function mockGraphQL(page: Page, overrides: Record<string, unknown> = {}) {
  await page.route('**/graphql', async (route) => {
    const body = route.request().postDataJSON() as { operationName?: string; query?: string } | null
    const name =
      body?.operationName ?? /(?:query|mutation)\s+(\w+)/.exec(body?.query ?? '')?.[1] ?? ''
    const data = overrides[name] ?? fixtures[name]
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify(
        data
          ? { data }
          : {
              errors: [{ message: `No fixture for ${name}`, extensions: { code: 'BAD_REQUEST' } }],
            },
      ),
    })
  })
}

async function signIn(page: Page) {
  await mockGraphQL(page)
  await page.goto('/login')
  await page.getByLabel('Email').fill('ada@example.com')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('Password').fill('password123')
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page).toHaveURL(/\/chat$/)
}

test('anonymous visitors are sent to sign in', async ({ page }) => {
  await mockGraphQL(page)
  await page.goto('/chat')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { name: 'Log in or sign up' })).toBeVisible()
})

test('the login form validates before calling the server', async ({ page }) => {
  let called = false
  await page.route('**/graphql', (route) => {
    called = true
    return route.abort()
  })
  await page.goto('/login')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('Enter a valid email address')).toBeVisible()
  expect(called).toBe(false)
})

test('signing in opens the chat with conversations, models and limits', async ({ page }) => {
  await signIn(page)
  await expect(page.getByRole('heading', { name: /How can I help, Ada\?/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Claude Sonnet 5.5' })).toBeVisible()
  await expect(page.getByText('42 messages left today')).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Message' })).toBeVisible()
  if ((page.viewportSize()?.width ?? 0) < 1024) {
    await expect(page.getByRole('navigation', { name: 'Conversations' })).toBeHidden()
    await page.getByRole('button', { name: 'Open conversations' }).click()
  }
  await expect(page.getByRole('link', { name: 'Trip to Kyoto' })).toBeVisible()
})

test('locked models are shown but not selectable', async ({ page }) => {
  await signIn(page)
  await page.getByRole('button', { name: 'Claude Sonnet 5.5' }).click()
  const locked = page.getByRole('menuitem', { name: /GPT X/ })
  await expect(locked).toBeVisible()
  await expect(locked).toHaveAttribute('aria-disabled', 'true')
  await expect(page.getByText('Not on your plan')).toBeVisible()
})

test('the theme can be switched', async ({ page }) => {
  await signIn(page)
  const html = page.locator('html')
  await page.getByRole('button', { name: /^Theme: system/ }).click()
  await expect(html).not.toHaveClass(/dark/)
  await page.getByRole('button', { name: /^Theme: light/ }).click()
  await expect(html).toHaveClass(/dark/)
})

test('non-admins cannot open the admin area', async ({ page }) => {
  await signIn(page)
  await page.goto('/admin/users')
  await expect(page.getByRole('heading', { name: "You don't have access" })).toBeVisible()
})

test('pages fit the screen without horizontal scrolling', async ({ page }) => {
  await signIn(page)
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  )
  expect(overflow).toBeLessThanOrEqual(0)
})
