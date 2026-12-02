import { gql, type TypedDocumentNode } from '@apollo/client'

import type * as T from '@/graphql/generated/graphql'
import { ConversationFields, DocumentFields, MeFields, PaymentFields } from '@/graphql/fragments'

export const LoginMutation: TypedDocumentNode<T.LoginMutation, T.LoginMutationVariables> = gql`
  mutation Login($input: LoginInput!) {
    login(input: $input) {
      accessToken
      refreshToken
      expiresIn
    }
  }
`

export const GoogleLoginMutation: TypedDocumentNode<
  T.GoogleLoginMutation,
  T.GoogleLoginMutationVariables
> = gql`
  mutation GoogleLogin($idToken: String!) {
    googleLogin(idToken: $idToken) {
      accessToken
      refreshToken
      expiresIn
      isNewUser
    }
  }
`

export const RefreshTokenMutation: TypedDocumentNode<
  T.RefreshTokenMutation,
  T.RefreshTokenMutationVariables
> = gql`
  mutation RefreshToken($input: RefreshTokenInput!) {
    refreshToken(input: $input) {
      accessToken
      refreshToken
      expiresIn
    }
  }
`

export const RegisterMutation: TypedDocumentNode<T.RegisterMutation, T.RegisterMutationVariables> =
  gql`
    mutation Register($input: RegisterInput!) {
      register(input: $input) {
        id
        email
      }
    }
  `

export const LogoutMutation: TypedDocumentNode<T.LogoutMutation, T.LogoutMutationVariables> = gql`
  mutation Logout($input: RefreshTokenInput!) {
    logout(input: $input) {
      success
    }
  }
`

export const LogoutAllMutation: TypedDocumentNode<
  T.LogoutAllMutation,
  T.LogoutAllMutationVariables
> = gql`
  mutation LogoutAll {
    logoutAll {
      success
      message
    }
  }
`

export const ForgotPasswordMutation: TypedDocumentNode<
  T.ForgotPasswordMutation,
  T.ForgotPasswordMutationVariables
> = gql`
  mutation ForgotPassword($input: ForgotPasswordInput!) {
    forgotPassword(input: $input) {
      success
      message
    }
  }
`

export const VerifyEmailMutation: TypedDocumentNode<
  T.VerifyEmailMutation,
  T.VerifyEmailMutationVariables
> = gql`
  mutation VerifyEmail($token: String!) {
    verifyEmail(token: $token) {
      success
      message
    }
  }
`

export const RequestEmailVerificationMutation: TypedDocumentNode<
  T.RequestEmailVerificationMutation,
  T.RequestEmailVerificationMutationVariables
> = gql`
  mutation RequestEmailVerification {
    requestEmailVerification {
      success
      message
    }
  }
`

export const ResetPasswordMutation: TypedDocumentNode<
  T.ResetPasswordMutation,
  T.ResetPasswordMutationVariables
> = gql`
  mutation ResetPassword($input: ResetPasswordInput!) {
    resetPassword(input: $input) {
      success
      message
    }
  }
`

export const ChangePasswordMutation: TypedDocumentNode<
  T.ChangePasswordMutation,
  T.ChangePasswordMutationVariables
> = gql`
  mutation ChangePassword($input: ChangePasswordInput!) {
    changePassword(input: $input) {
      success
      message
    }
  }
`

export const UpdateMeMutation: TypedDocumentNode<T.UpdateMeMutation, T.UpdateMeMutationVariables> =
  gql`
    mutation UpdateMe($input: UpdateProfileInput!) {
      updateMe(input: $input) {
        ...MeFields
      }
    }
    ${MeFields}
  `

export const MarkNotificationReadMutation: TypedDocumentNode<
  T.MarkNotificationReadMutation,
  T.MarkNotificationReadMutationVariables
> = gql`
  mutation MarkNotificationRead($id: UUID!) {
    markNotificationRead(id: $id) {
      success
    }
  }
`

export const MarkNotificationUnreadMutation: TypedDocumentNode<
  T.MarkNotificationUnreadMutation,
  T.MarkNotificationUnreadMutationVariables
> = gql`
  mutation MarkNotificationUnread($id: UUID!) {
    markNotificationUnread(id: $id) {
      success
    }
  }
`

export const MarkAllNotificationsReadMutation: TypedDocumentNode<
  T.MarkAllNotificationsReadMutation,
  T.MarkAllNotificationsReadMutationVariables
> = gql`
  mutation MarkAllNotificationsRead {
    markAllNotificationsRead {
      success
      message
    }
  }
`

export const CreateConversationMutation: TypedDocumentNode<
  T.CreateConversationMutation,
  T.CreateConversationMutationVariables
> = gql`
  mutation CreateConversation($input: CreateConversationInput) {
    createConversation(input: $input) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const UpdateConversationMutation: TypedDocumentNode<
  T.UpdateConversationMutation,
  T.UpdateConversationMutationVariables
> = gql`
  mutation UpdateConversation($id: UUID!, $input: UpdateConversationInput!) {
    updateConversation(id: $id, input: $input) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const DeleteConversationMutation: TypedDocumentNode<
  T.DeleteConversationMutation,
  T.DeleteConversationMutationVariables
> = gql`
  mutation DeleteConversation($id: UUID!) {
    deleteConversation(id: $id) {
      success
    }
  }
`

export const PinConversationMutation: TypedDocumentNode<
  T.PinConversationMutation,
  T.PinConversationMutationVariables
> = gql`
  mutation PinConversation($id: UUID!) {
    pinConversation(id: $id) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const UnpinConversationMutation: TypedDocumentNode<
  T.UnpinConversationMutation,
  T.UnpinConversationMutationVariables
> = gql`
  mutation UnpinConversation($id: UUID!) {
    unpinConversation(id: $id) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const ArchiveConversationMutation: TypedDocumentNode<
  T.ArchiveConversationMutation,
  T.ArchiveConversationMutationVariables
> = gql`
  mutation ArchiveConversation($id: UUID!) {
    archiveConversation(id: $id) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const UnarchiveConversationMutation: TypedDocumentNode<
  T.UnarchiveConversationMutation,
  T.UnarchiveConversationMutationVariables
> = gql`
  mutation UnarchiveConversation($id: UUID!) {
    unarchiveConversation(id: $id) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const SetActiveMessageMutation: TypedDocumentNode<
  T.SetActiveMessageMutation,
  T.SetActiveMessageMutationVariables
> = gql`
  mutation SetActiveMessage($conversationId: UUID!, $messageId: UUID!) {
    setActiveMessage(conversationId: $conversationId, messageId: $messageId) {
      ...ConversationFields
    }
  }
  ${ConversationFields}
`

export const StopGenerationMutation: TypedDocumentNode<
  T.StopGenerationMutation,
  T.StopGenerationMutationVariables
> = gql`
  mutation StopGeneration($conversationId: UUID!, $messageId: UUID!) {
    stopGeneration(conversationId: $conversationId, messageId: $messageId) {
      success
    }
  }
`

export const RateMessageMutation: TypedDocumentNode<
  T.RateMessageMutation,
  T.RateMessageMutationVariables
> = gql`
  mutation RateMessage($messageId: UUID!, $input: FeedbackInput!) {
    rateMessage(messageId: $messageId, input: $input) {
      success
    }
  }
`

export const InitializeDocumentUploadMutation: TypedDocumentNode<
  T.InitializeDocumentUploadMutation,
  T.InitializeDocumentUploadMutationVariables
> = gql`
  mutation InitializeDocumentUpload($input: InitializeDocumentUploadInput!) {
    initializeDocumentUpload(input: $input) {
      documentId
      method
      url
      fields
      headers
      maxBytes
      expiresAt
    }
  }
`

export const CompleteDocumentUploadMutation: TypedDocumentNode<
  T.CompleteDocumentUploadMutation,
  T.CompleteDocumentUploadMutationVariables
> = gql`
  mutation CompleteDocumentUpload($documentId: UUID!) {
    completeDocumentUpload(documentId: $documentId) {
      ...DocumentFields
    }
  }
  ${DocumentFields}
`

export const DeleteDocumentMutation: TypedDocumentNode<
  T.DeleteDocumentMutation,
  T.DeleteDocumentMutationVariables
> = gql`
  mutation DeleteDocument($id: UUID!) {
    deleteDocument(id: $id) {
      success
    }
  }
`

export const RetryDocumentMutation: TypedDocumentNode<
  T.RetryDocumentMutation,
  T.RetryDocumentMutationVariables
> = gql`
  mutation RetryDocument($id: UUID!) {
    retryDocumentProcessing(id: $id) {
      ...DocumentFields
    }
  }
  ${DocumentFields}
`

export const AttachDocumentMutation: TypedDocumentNode<
  T.AttachDocumentMutation,
  T.AttachDocumentMutationVariables
> = gql`
  mutation AttachDocument($conversationId: UUID!, $documentId: UUID!) {
    attachDocumentToConversation(conversationId: $conversationId, documentId: $documentId) {
      ...DocumentFields
    }
  }
  ${DocumentFields}
`

export const DetachDocumentMutation: TypedDocumentNode<
  T.DetachDocumentMutation,
  T.DetachDocumentMutationVariables
> = gql`
  mutation DetachDocument($conversationId: UUID!, $documentId: UUID!) {
    detachDocumentFromConversation(conversationId: $conversationId, documentId: $documentId) {
      ...DocumentFields
    }
  }
  ${DocumentFields}
`

export const ChangePlanMutation: TypedDocumentNode<
  T.ChangePlanMutation,
  T.ChangePlanMutationVariables
> = gql`
  mutation ChangePlan($planId: UUID!) {
    changePlan(planId: $planId) {
      action
      subscription {
        id
        status
      }
    }
  }
`

export const CancelSubscriptionMutation: TypedDocumentNode<
  T.CancelSubscriptionMutation,
  T.CancelSubscriptionMutationVariables
> = gql`
  mutation CancelSubscription($immediately: Boolean!) {
    cancelSubscription(immediately: $immediately) {
      id
      status
    }
  }
`

export const CancelPendingSubscriptionMutation: TypedDocumentNode<
  T.CancelPendingSubscriptionMutation,
  T.CancelPendingSubscriptionMutationVariables
> = gql`
  mutation CancelPendingSubscription {
    cancelPendingSubscription {
      id
      status
    }
  }
`

export const ResumeSubscriptionMutation: TypedDocumentNode<
  T.ResumeSubscriptionMutation,
  T.ResumeSubscriptionMutationVariables
> = gql`
  mutation ResumeSubscription {
    resumeSubscription {
      id
      status
    }
  }
`

export const SetAutoRenewMutation: TypedDocumentNode<
  T.SetAutoRenewMutation,
  T.SetAutoRenewMutationVariables
> = gql`
  mutation SetAutoRenew($autoRenew: Boolean!) {
    setAutoRenew(autoRenew: $autoRenew) {
      id
      autoRenew
    }
  }
`

export const CheckoutMutation: TypedDocumentNode<T.CheckoutMutation, T.CheckoutMutationVariables> =
  gql`
    mutation Checkout($input: CheckoutInput!, $idempotencyKey: String) {
      checkout(input: $input, idempotencyKey: $idempotencyKey) {
        paymentId
        provider
        orderId
        status
        recurring
        amount
        baseAmount
        taxAmount
        currency
        clientData
      }
    }
  `

export const RenewalCheckoutMutation: TypedDocumentNode<
  T.RenewalCheckoutMutation,
  T.RenewalCheckoutMutationVariables
> = gql`
  mutation RenewalCheckout($input: RenewalCheckoutInput!, $idempotencyKey: String) {
    renewalCheckout(input: $input, idempotencyKey: $idempotencyKey) {
      paymentId
      provider
      orderId
      status
      recurring
      amount
      baseAmount
      taxAmount
      currency
      clientData
    }
  }
`

export const VerifyRazorpayMutation: TypedDocumentNode<
  T.VerifyRazorpayMutation,
  T.VerifyRazorpayMutationVariables
> = gql`
  mutation VerifyRazorpay($input: RazorpayVerifyInput!) {
    verifyRazorpayPayment(input: $input) {
      ...PaymentFields
    }
  }
  ${PaymentFields}
`

export const ConfirmStripeMutation: TypedDocumentNode<
  T.ConfirmStripeMutation,
  T.ConfirmStripeMutationVariables
> = gql`
  mutation ConfirmStripe($sessionId: String!) {
    confirmStripePayment(sessionId: $sessionId) {
      ...PaymentFields
    }
  }
  ${PaymentFields}
`

export const CancelPaymentMutation: TypedDocumentNode<
  T.CancelPaymentMutation,
  T.CancelPaymentMutationVariables
> = gql`
  mutation CancelPayment($paymentId: UUID!) {
    cancelPayment(paymentId: $paymentId) {
      id
      status
    }
  }
`

export const SaveBillingProfileMutation: TypedDocumentNode<
  T.SaveBillingProfileMutation,
  T.SaveBillingProfileMutationVariables
> = gql`
  mutation SaveBillingProfile($input: BillingProfileInput!) {
    saveBillingProfile(input: $input) {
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
