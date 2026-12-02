import { gql, type TypedDocumentNode } from '@apollo/client'

import type * as T from '@/graphql/generated/graphql'
import {
  ConversationFields,
  DocumentFields,
  InvoiceFields,
  MeFields,
  MessageFields,
  PaymentFields,
  PlanFields,
  RemainingFields,
  SubscriptionFields,
} from '@/graphql/fragments'

export const MeQuery: TypedDocumentNode<T.MeQuery, T.MeQueryVariables> = gql`
  query Me {
    me {
      ...MeFields
    }
  }
  ${MeFields}
`

export const NotificationsQuery: TypedDocumentNode<
  T.NotificationsQuery,
  T.NotificationsQueryVariables
> = gql`
  query Notifications($unreadOnly: Boolean!, $offset: Int!, $limit: Int!) {
    notifications(unreadOnly: $unreadOnly, offset: $offset, limit: $limit) {
      total
      hasMore
      items {
        id
        type
        title
        body
        readAt
        createdAt
      }
    }
  }
`

export const UnreadCountQuery: TypedDocumentNode<T.UnreadCountQuery, T.UnreadCountQueryVariables> =
  gql`
    query UnreadCount {
      notifications(unreadOnly: true, offset: 0, limit: 1) {
        total
      }
    }
  `

export const ModelsQuery: TypedDocumentNode<T.ModelsQuery, T.ModelsQueryVariables> = gql`
  query Models {
    models {
      id
      provider
      name
      displayName
      contextWindow
      maxOutputTokens
      supportsVision
      isDefault
      available
    }
  }
`

export const ConversationsQuery: TypedDocumentNode<
  T.ConversationsQuery,
  T.ConversationsQueryVariables
> = gql`
  query Conversations(
    $q: String
    $archived: Boolean!
    $pinned: Boolean
    $offset: Int!
    $limit: Int!
  ) {
    conversations(q: $q, archived: $archived, pinned: $pinned, offset: $offset, limit: $limit) {
      total
      hasMore
      items {
        ...ConversationFields
      }
    }
  }
  ${ConversationFields}
`

export const ConversationQuery: TypedDocumentNode<
  T.ConversationQuery,
  T.ConversationQueryVariables
> = gql`
  query Conversation($id: UUID!) {
    conversation(id: $id) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const MessagesQuery: TypedDocumentNode<T.MessagesQuery, T.MessagesQueryVariables> = gql`
  query Messages($conversationId: UUID!, $leafId: UUID, $offset: Int!, $limit: Int!) {
    messages(conversationId: $conversationId, leafId: $leafId, offset: $offset, limit: $limit) {
      total
      hasMore
      items {
        ...MessageFields
      }
    }
  }
  ${MessageFields}
`

export const ConversationDocumentsQuery: TypedDocumentNode<
  T.ConversationDocumentsQuery,
  T.ConversationDocumentsQueryVariables
> = gql`
  query ConversationDocuments($conversationId: UUID!) {
    conversationDocuments(conversationId: $conversationId) {
      ...DocumentFields
    }
  }
  ${DocumentFields}
`

export const DocumentsQuery: TypedDocumentNode<T.DocumentsQuery, T.DocumentsQueryVariables> = gql`
  query Documents(
    $search: String
    $status: [DocumentStatus!]
    $sortBy: DocumentSort!
    $descending: Boolean!
    $offset: Int!
    $limit: Int!
  ) {
    documents(
      search: $search
      status: $status
      sortBy: $sortBy
      descending: $descending
      offset: $offset
      limit: $limit
    ) {
      total
      hasMore
      items {
        ...DocumentFields
      }
    }
  }
  ${DocumentFields}
`

export const DocumentsCsvQuery: TypedDocumentNode<
  T.DocumentsCsvQuery,
  T.DocumentsCsvQueryVariables
> = gql`
  query DocumentsCsv {
    documentsCsv
  }
`

export const EntitlementsQuery: TypedDocumentNode<
  T.EntitlementsQuery,
  T.EntitlementsQueryVariables
> = gql`
  query Entitlements {
    entitlements {
      planCode
      planName
      subscriptionStatus
      accessEndsAt
      allowedModelIds
      ragEnabled
      documentUploadEnabled
      maxDocuments
      maxFileSizeMb
      dailyMessageLimit
      dailyTokenLimit
      monthlyTokenLimit
      monthlyCostLimit
      remaining {
        ...RemainingFields
      }
    }
  }
  ${RemainingFields}
`

export const RemainingLimitsQuery: TypedDocumentNode<
  T.RemainingLimitsQuery,
  T.RemainingLimitsQueryVariables
> = gql`
  query RemainingLimits {
    remainingLimits {
      ...RemainingFields
    }
  }
  ${RemainingFields}
`

export const UsageQuery: TypedDocumentNode<T.UsageQuery, T.UsageQueryVariables> = gql`
  query Usage($days: Int!) {
    usage {
      planCode
      planName
      subscriptionEndsAt
      dailyMessageLimit
      messagesToday
      dailyTokenLimit
      tokensToday
      monthlyTokenLimit
      tokensThisPeriod
      costToday
      monthlyCostLimit
      costThisPeriod
      periodStart
      timezone
      resetsAt
    }
    usageHistory(days: $days) {
      usageDate
      messageCount
      inputTokens
      outputTokens
      cost
    }
  }
`

export const PlansQuery: TypedDocumentNode<T.PlansQuery, T.PlansQueryVariables> = gql`
  query Plans {
    plans {
      ...PlanFields
    }
  }
  ${PlanFields}
`

export const SubscriptionOverviewQuery: TypedDocumentNode<
  T.SubscriptionOverviewQuery,
  T.SubscriptionOverviewQueryVariables
> = gql`
  query SubscriptionOverview {
    currentSubscription {
      ...SubscriptionFields
    }
    pendingSubscription {
      ...SubscriptionFields
    }
  }
  ${SubscriptionFields}
`

export const SubscriptionHistoryQuery: TypedDocumentNode<
  T.SubscriptionHistoryQuery,
  T.SubscriptionHistoryQueryVariables
> = gql`
  query SubscriptionHistory($offset: Int!, $limit: Int!) {
    subscriptions(offset: $offset, limit: $limit) {
      total
      hasMore
      items {
        ...SubscriptionFields
      }
    }
  }
  ${SubscriptionFields}
`

export const PaymentsQuery: TypedDocumentNode<T.PaymentsQuery, T.PaymentsQueryVariables> = gql`
  query Payments($offset: Int!, $limit: Int!) {
    payments(offset: $offset, limit: $limit) {
      total
      hasMore
      items {
        ...PaymentFields
      }
    }
  }
  ${PaymentFields}
`

export const InvoicesQuery: TypedDocumentNode<T.InvoicesQuery, T.InvoicesQueryVariables> = gql`
  query Invoices($offset: Int!, $limit: Int!) {
    invoices(offset: $offset, limit: $limit) {
      total
      hasMore
      items {
        ...InvoiceFields
      }
    }
  }
  ${InvoiceFields}
`

export const BillingProfileQuery: TypedDocumentNode<
  T.BillingProfileQuery,
  T.BillingProfileQueryVariables
> = gql`
  query BillingProfile {
    billingProfile {
      legalName
      email
      phone
      city
      state
      postalCode
      country
      gstin
      updatedAt
    }
  }
`
