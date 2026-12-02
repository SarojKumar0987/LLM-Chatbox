import { gql, type DocumentNode, type TypedDocumentNode } from '@apollo/client'

import type * as T from '@/graphql/generated/graphql'

export const ChatEventFields: DocumentNode = gql`
  fragment ChatEventFields on ChatEvent {
    __typename
    ... on MessageStartEvent {
      conversationId
      userMessageId
      assistantMessageId
      model
    }
    ... on SourcesEvent {
      sources {
        index
        documentId
        fileName
        pageStart
        pageEnd
        snippet
      }
    }
    ... on DeltaEvent {
      text
    }
    ... on DoneEvent {
      assistantMessageId
      status
      finishReason
      durationMs
      usage {
        inputTokens
        outputTokens
      }
    }
    ... on ErrorEvent {
      code
      message
      assistantMessageId
    }
    ... on TitleEvent {
      conversationId
      title
    }
  }
`

export const SendMessageSubscription: TypedDocumentNode<
  T.SendMessageSubscription,
  T.SendMessageSubscriptionVariables
> = gql`
  subscription SendMessage($conversationId: UUID!, $input: SendMessageInput!) {
    sendMessage(conversationId: $conversationId, input: $input) {
      ...ChatEventFields
    }
  }
  ${ChatEventFields}
`

export const EditMessageSubscription: TypedDocumentNode<
  T.EditMessageSubscription,
  T.EditMessageSubscriptionVariables
> = gql`
  subscription EditMessage($conversationId: UUID!, $messageId: UUID!, $input: EditMessageInput!) {
    editMessage(conversationId: $conversationId, messageId: $messageId, input: $input) {
      ...ChatEventFields
    }
  }
  ${ChatEventFields}
`

export const RegenerateReplySubscription: TypedDocumentNode<
  T.RegenerateReplySubscription,
  T.RegenerateReplySubscriptionVariables
> = gql`
  subscription RegenerateReply($conversationId: UUID!, $messageId: UUID!, $input: RegenerateInput) {
    regenerateReply(conversationId: $conversationId, messageId: $messageId, input: $input) {
      ...ChatEventFields
    }
  }
  ${ChatEventFields}
`

export const DocumentProgressSubscription: TypedDocumentNode<
  T.DocumentProgressSubscription,
  T.DocumentProgressSubscriptionVariables
> = gql`
  subscription DocumentProgress($documentId: UUID!) {
    documentProgress(documentId: $documentId) {
      id
      status
      stage
      progress
      errorMessage
      chunkCount
      updatedAt
    }
  }
`

export const NotificationReceivedSubscription: TypedDocumentNode<
  T.NotificationReceivedSubscription,
  T.NotificationReceivedSubscriptionVariables
> = gql`
  subscription NotificationReceived($since: DateTime) {
    notificationReceived(since: $since) {
      id
      type
      title
      body
      readAt
      createdAt
    }
  }
`
