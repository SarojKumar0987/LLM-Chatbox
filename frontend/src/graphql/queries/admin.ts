import { gql, type TypedDocumentNode } from '@apollo/client'

import type * as T from '@/graphql/generated/graphql'
import { InvoiceFields, PlanFields, UserFields } from '@/graphql/fragments'

export const AdminDashboardQuery: TypedDocumentNode<
  T.AdminDashboardQuery,
  T.AdminDashboardQueryVariables
> = gql`
  query AdminDashboard($since: DateTime, $until: DateTime) {
    adminDashboard(since: $since, until: $until) {
      since
      until
      generatedAt
      users {
        total
        active
        verified
        new
        activeInPeriod
      }
      subscriptions {
        activePaid
        activeFree
        pending
        newPaid
        byPlan {
          planCode
          count
        }
      }
      revenue {
        currency
        gross
        refunded
        net
        payments
      }
      chat {
        conversations
        newConversations
        messages
        failedMessages
      }
      usage {
        inputTokens
        outputTokens
        totalTokens
        cost
        llmCalls
      }
      providers {
        provider
        llmCalls
        inputTokens
        outputTokens
        cost
      }
      api {
        requests
        clientErrors
        serverErrors
        averageDurationMs
        graphqlRequests
      }
    }
  }
`

export const UsageStatsQuery: TypedDocumentNode<T.UsageStatsQuery, T.UsageStatsQueryVariables> =
  gql`
    query UsageStats($days: Int!, $top: Int!) {
      usageStats(days: $days, top: $top) {
        since
        activeUsers
        messages
        inputTokens
        outputTokens
        cost
        averageCostPerMessage
        byModel {
          model
          requests
          inputTokens
          outputTokens
          cost
        }
        topUsers {
          userId
          email
          messages
          tokens
          cost
        }
      }
    }
  `

export const CacheStatsQuery: TypedDocumentNode<T.CacheStatsQuery, T.CacheStatsQueryVariables> =
  gql`
    query CacheStats {
      cacheStats {
        redisOk
        latencyMs
        error
        usedMemory
        connectedClients
        keyspaceHits
        keyspaceMisses
        processHits
        processMisses
        processErrors
        hitRate
        keys {
          group
          keys
        }
      }
    }
  `

export const AdminUsersQuery: TypedDocumentNode<T.AdminUsersQuery, T.AdminUsersQueryVariables> =
  gql`
    query AdminUsers($filter: UserFilter, $sort: UserSort, $offset: Int!, $limit: Int!) {
      users(filter: $filter, sort: $sort, offset: $offset, limit: $limit) {
        total
        items {
          ...UserFields
        }
      }
    }
    ${UserFields}
  `

export const RolesQuery: TypedDocumentNode<T.RolesQuery, T.RolesQueryVariables> = gql`
  query Roles {
    roles {
      id
      name
      description
      createdAt
      permissions {
        id
        name
      }
    }
  }
`

export const PermissionsQuery: TypedDocumentNode<
  T.AdminPermissionsQuery,
  T.AdminPermissionsQueryVariables
> = gql`
  query AdminPermissions($search: String, $offset: Int!, $limit: Int!) {
    permissions(search: $search, offset: $offset, limit: $limit) {
      total
      items {
        id
        name
        description
        isBuiltIn
      }
    }
  }
`

export const LlmProvidersQuery: TypedDocumentNode<
  T.LlmProvidersQuery,
  T.LlmProvidersQueryVariables
> = gql`
  query LlmProviders {
    llmProviders {
      id
      name
      displayName
      isActive
      configured
      modelCount
      createdAt
    }
  }
`

export const AdminModelsQuery: TypedDocumentNode<T.AdminModelsQuery, T.AdminModelsQueryVariables> =
  gql`
    query AdminModels($providerId: UUID, $includeInactive: Boolean!) {
      adminLlmModels(providerId: $providerId, includeInactive: $includeInactive) {
        id
        providerId
        provider
        name
        displayName
        contextWindow
        maxOutputTokens
        inputPricePerMillion
        outputPricePerMillion
        supportsVision
        supportsTools
        supportsTemperature
        defaultTemperature
        isDefault
        settings
        isActive
      }
    }
  `

export const AdminPlansQuery: TypedDocumentNode<T.AdminPlansQuery, T.AdminPlansQueryVariables> =
  gql`
    query AdminPlans {
      adminPlans {
        ...PlanFields
      }
    }
    ${PlanFields}
  `

export const AdminSubscriptionsQuery: TypedDocumentNode<
  T.AdminSubscriptionsQuery,
  T.AdminSubscriptionsQueryVariables
> = gql`
  query AdminSubscriptions($filter: AdminSubscriptionFilter, $offset: Int!, $limit: Int!) {
    adminSubscriptions(filter: $filter, offset: $offset, limit: $limit) {
      total
      items {
        id
        userId
        status
        provider
        price
        currency
        currentPeriodEnd
        autoRenew
        cancelAtPeriodEnd
        endReason
        createdAt
        plan {
          code
          name
        }
        user {
          id
          email
        }
      }
    }
  }
`

export const AdminPaymentsQuery: TypedDocumentNode<
  T.AdminPaymentsQuery,
  T.AdminPaymentsQueryVariables
> = gql`
  query AdminPayments(
    $status: PaymentStatus
    $provider: PaymentProvider
    $userId: UUID
    $since: DateTime
    $until: DateTime
    $offset: Int!
    $limit: Int!
  ) {
    adminPayments(
      status: $status
      provider: $provider
      userId: $userId
      since: $since
      until: $until
      offset: $offset
      limit: $limit
    ) {
      total
      items {
        id
        userId
        provider
        purpose
        amount
        amountRefunded
        currency
        status
        method
        paidAt
        createdAt
        user {
          id
          email
        }
      }
    }
  }
`

export const RefundsQuery: TypedDocumentNode<T.RefundsQuery, T.RefundsQueryVariables> = gql`
  query Refunds($paymentId: UUID, $offset: Int!, $limit: Int!) {
    refunds(paymentId: $paymentId, offset: $offset, limit: $limit) {
      total
      items {
        id
        paymentId
        provider
        amount
        currency
        reason
        status
        failureReason
        processedAt
        createdAt
      }
    }
  }
`

export const AdminInvoicesQuery: TypedDocumentNode<
  T.AdminInvoicesQuery,
  T.AdminInvoicesQueryVariables
> = gql`
  query AdminInvoices($filter: AdminInvoiceFilter, $offset: Int!, $limit: Int!) {
    adminInvoices(filter: $filter, offset: $offset, limit: $limit) {
      total
      items {
        ...InvoiceFields
      }
    }
  }
  ${InvoiceFields}
`

export const AdminNotificationsQuery: TypedDocumentNode<
  T.AdminNotificationsQuery,
  T.AdminNotificationsQueryVariables
> = gql`
  query AdminNotifications($filter: AdminNotificationFilter, $offset: Int!, $limit: Int!) {
    adminNotifications(filter: $filter, offset: $offset, limit: $limit) {
      total
      items {
        id
        type
        title
        body
        readAt
        createdAt
        user {
          id
          email
        }
      }
    }
  }
`

export const AuditLogsQuery: TypedDocumentNode<T.AuditLogsQuery, T.AuditLogsQueryVariables> = gql`
  query AuditLogs($filter: AuditLogFilter, $offset: Int!, $limit: Int!) {
    auditLogs(filter: $filter, offset: $offset, limit: $limit) {
      total
      items {
        id
        action
        entityType
        entityId
        oldValues
        newValues
        ipAddress
        requestId
        createdAt
        actor {
          id
          email
        }
      }
    }
  }
`

export const ApiLogsQuery: TypedDocumentNode<T.ApiLogsQuery, T.ApiLogsQueryVariables> = gql`
  query ApiLogs($filter: ApiLogFilter, $offset: Int!, $limit: Int!) {
    apiLogs(filter: $filter, offset: $offset, limit: $limit) {
      total
      items {
        id
        method
        path
        statusCode
        durationMs
        ipAddress
        requestId
        createdAt
        user {
          id
          email
        }
      }
    }
  }
`
