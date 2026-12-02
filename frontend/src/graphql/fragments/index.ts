import { gql, type DocumentNode } from '@apollo/client'

export const MeFields: DocumentNode = gql`
  fragment MeFields on Me {
    id
    email
    fullName
    isActive
    isVerified
    role
    permissions
    lastLoginAt
    createdAt
  }
`

export const ConversationFields: DocumentNode = gql`
  fragment ConversationFields on Conversation {
    id
    title
    modelId
    systemPrompt
    isArchived
    isPinned
    pinnedAt
    activeMessageId
    lastMessageAt
    createdAt
    updatedAt
    model {
      id
      provider
      name
      displayName
    }
  }
`

export const MessageFields: DocumentNode = gql`
  fragment MessageFields on Message {
    id
    parentId
    role
    status
    content
    modelId
    inputTokens
    outputTokens
    finishReason
    errorMessage
    durationMs
    createdAt
    siblingIds
    sources {
      rank
      documentId
      fileName
      pageStart
      pageEnd
      snippet
      score
    }
  }
`

export const DocumentFields: DocumentNode = gql`
  fragment DocumentFields on Document {
    id
    fileName
    contentType
    sizeBytes
    status
    stage
    progress
    errorMessage
    chunkCount
    pageCount
    createdAt
    updatedAt
    processedAt
  }
`

export const PlanFields: DocumentNode = gql`
  fragment PlanFields on Plan {
    id
    code
    name
    description
    price
    currency
    billingInterval
    validity
    dailyMessageLimit
    dailyTokenLimit
    monthlyTokenLimit
    monthlyCostLimit
    features
    modelIds
    providers
    isActive
    sortOrder
  }
`

export const SubscriptionFields: DocumentNode = gql`
  fragment SubscriptionFields on PlanSubscriptionDetail {
    id
    status
    provider
    price
    currency
    billingInterval
    currentPeriodStart
    currentPeriodEnd
    autoRenew
    cancelAtPeriodEnd
    canceledAt
    endedAt
    endReason
    scheduledPlanId
    renewsSubscriptionId
    isUnlimited
    remainingDays
    createdAt
    plan {
      id
      code
      name
      billingInterval
    }
  }
`

export const PaymentFields: DocumentNode = gql`
  fragment PaymentFields on Payment {
    id
    subscriptionId
    provider
    purpose
    amount
    baseAmount
    taxAmount
    amountRefunded
    currency
    status
    method
    failureReason
    paidAt
    createdAt
  }
`

export const InvoiceFields: DocumentNode = gql`
  fragment InvoiceFields on Invoice {
    id
    kind
    invoiceNumber
    paymentId
    originalInvoiceId
    amount
    taxAmount
    totalAmount
    currency
    status
    issuedAt
    createdAt
  }
`

export const RemainingFields: DocumentNode = gql`
  fragment RemainingFields on RemainingLimits {
    messagesLeftToday
    tokensLeftToday
    tokensLeftThisPeriod
    costLeftThisPeriod
    requestsPerMinute
    resetsAt
    periodResetsAt
  }
`

export const UserFields: DocumentNode = gql`
  fragment UserFields on User {
    id
    email
    fullName
    isActive
    isVerified
    lastLoginAt
    createdAt
    role {
      id
      name
    }
  }
`
