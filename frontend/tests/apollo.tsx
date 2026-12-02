/** Test helpers for components that talk to GraphQL: a real ApolloClient + InMemoryCache whose
 * link answers each operation from a handler keyed by operation name (no network). Handlers
 * receive the variables, so tests can assert what was sent and vary the response. */
import { ApolloClient, ApolloLink, InMemoryCache } from '@apollo/client'
import { ApolloProvider } from '@apollo/client/react'
import { render, type RenderOptions } from '@testing-library/react'
import { Kind, type FragmentDefinitionNode, type SelectionSetNode } from 'graphql'
import type { ReactElement, ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { Observable } from 'rxjs'

import { TooltipProvider } from '@/components/ui/tooltip'

/** Returned by a handler to keep the operation pending forever (loading state). */
export const PENDING = Symbol('pending')

export class GqlError {
  readonly message: string
  readonly code: string | undefined
  readonly details: unknown

  constructor(message: string, code?: string, details?: unknown) {
    this.message = message
    this.code = code
    this.details = details
  }
}

export type Variables = Record<string, unknown>
export type Handler = (variables: Variables) => unknown
export type Handlers = Record<string, Handler | object>

export interface Call {
  operationName: string
  variables: Variables
}

type Fragments = Record<string, FragmentDefinitionNode>

function flatten(selectionSet: SelectionSetNode, fragments: Fragments) {
  const fields: { key: string; selectionSet: SelectionSetNode }[] = []
  const typeConditions: string[] = []
  const visit = (set: SelectionSetNode) => {
    for (const selection of set.selections) {
      if (selection.kind === Kind.FIELD) {
        if (selection.selectionSet) {
          fields.push({
            key: selection.alias?.value ?? selection.name.value,
            selectionSet: selection.selectionSet,
          })
        }
      } else if (selection.kind === Kind.FRAGMENT_SPREAD) {
        const fragment = fragments[selection.name.value]
        if (fragment) {
          typeConditions.push(fragment.typeCondition.name.value)
          visit(fragment.selectionSet)
        }
      } else {
        if (selection.typeCondition) typeConditions.push(selection.typeCondition.name.value)
        visit(selection.selectionSet)
      }
    }
  }
  visit(selectionSet)
  return { fields, typeConditions }
}

/** Fixtures are typed with the generated operation types, which have no __typename; the cache
 * needs it to match fragments, so it is filled in from the fragments' type conditions. */
function fillTypenames(value: unknown, selectionSet: SelectionSetNode, fragments: Fragments) {
  if (Array.isArray(value)) {
    for (const item of value) fillTypenames(item, selectionSet, fragments)
    return
  }
  if (!value || typeof value !== 'object') return
  const object = value as Record<string, unknown>
  const { fields, typeConditions } = flatten(selectionSet, fragments)
  if (!('__typename' in object) && typeConditions[0]) object.__typename = typeConditions[0]
  for (const field of fields) fillTypenames(object[field.key], field.selectionSet, fragments)
}

export function createMockClient(handlers: Handlers) {
  const calls: Call[] = []
  const link = new ApolloLink(
    (operation) =>
      new Observable((observer) => {
        const name = operation.operationName ?? ''
        const variables = (operation.variables ?? {}) as Variables
        calls.push({ operationName: name, variables })
        const handler = handlers[name]
        if (handler === undefined) {
          observer.next({ errors: [{ message: `No mock for ${name}` }] })
          observer.complete()
          return
        }
        let result: unknown
        try {
          result = typeof handler === 'function' ? (handler as Handler)(variables) : handler
        } catch (error) {
          observer.error(error)
          return
        }
        if (result === PENDING) return
        Promise.resolve(result).then(
          (value) => {
            if (value instanceof GqlError) {
              observer.next({
                errors: [
                  {
                    message: value.message,
                    extensions: { code: value.code, details: value.details },
                  },
                ],
              })
            } else {
              const data = structuredClone(value) as Record<string, unknown>
              const fragments: Fragments = {}
              let root: SelectionSetNode | undefined
              for (const definition of operation.query.definitions) {
                if (definition.kind === Kind.FRAGMENT_DEFINITION) {
                  fragments[definition.name.value] = definition
                } else if (definition.kind === Kind.OPERATION_DEFINITION) {
                  root = definition.selectionSet
                }
              }
              if (root) fillTypenames(data, root, fragments)
              observer.next({ data })
            }
            observer.complete()
          },
          (error: unknown) => observer.error(error),
        )
      }),
  )
  const client = new ApolloClient({ link, cache: new InMemoryCache() })
  return { client, calls }
}

/** Calls made for one operation, in order. */
export function callsTo(calls: Call[], operationName: string): Variables[] {
  return calls.filter((c) => c.operationName === operationName).map((c) => c.variables)
}

interface Options extends Omit<RenderOptions, 'wrapper'> {
  handlers?: Handlers
  route?: string
  /** Route pattern for the UI under test; other paths render "page: <path>" markers. */
  path?: string
  extraRoutes?: string[]
}

export function renderWithGraphQL(
  ui: ReactElement,
  { handlers = {}, route = '/', path, extraRoutes = [], ...options }: Options = {},
) {
  const mock = createMockClient(handlers)
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <ApolloProvider client={mock.client}>
        <TooltipProvider>
          <MemoryRouter initialEntries={[route]}>{children}</MemoryRouter>
        </TooltipProvider>
      </ApolloProvider>
    )
  }
  const content = path ? (
    <Routes>
      <Route path={path} element={ui} />
      {extraRoutes.map((p) => (
        <Route key={p} path={p} element={<p>page: {p}</p>} />
      ))}
    </Routes>
  ) : (
    ui
  )
  const result = render(content, { wrapper: Wrapper, ...options })
  return { ...result, ...mock }
}
