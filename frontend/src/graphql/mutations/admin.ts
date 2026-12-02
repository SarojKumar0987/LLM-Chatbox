import { gql, type TypedDocumentNode } from '@apollo/client'

import type * as T from '@/graphql/generated/graphql'
import { UserFields } from '@/graphql/fragments'

export const CreateUserMutation: TypedDocumentNode<
  T.CreateUserMutation,
  T.CreateUserMutationVariables
> = gql`
  mutation CreateUser($input: CreateUserInput!) {
    createUser(input: $input) {
      ...UserFields
    }
  }
  ${UserFields}
`

export const UpdateUserMutation: TypedDocumentNode<
  T.UpdateUserMutation,
  T.UpdateUserMutationVariables
> = gql`
  mutation UpdateUser($id: UUID!, $input: UpdateUserInput!) {
    updateUser(id: $id, input: $input) {
      ...UserFields
    }
  }
  ${UserFields}
`

export const DeleteUserMutation: TypedDocumentNode<
  T.DeleteUserMutation,
  T.DeleteUserMutationVariables
> = gql`
  mutation DeleteUser($id: UUID!) {
    deleteUser(id: $id) {
      ...UserFields
    }
  }
  ${UserFields}
`

export const RevokeUserSessionsMutation: TypedDocumentNode<
  T.RevokeUserSessionsMutation,
  T.RevokeUserSessionsMutationVariables
> = gql`
  mutation RevokeUserSessions($userId: UUID!) {
    revokeUserSessions(userId: $userId) {
      id
    }
  }
`

export const CreateRoleMutation: TypedDocumentNode<
  T.CreateRoleMutation,
  T.CreateRoleMutationVariables
> = gql`
  mutation CreateRole($input: CreateRoleInput!) {
    createRole(input: $input) {
      id
      name
    }
  }
`

export const DeleteRoleMutation: TypedDocumentNode<
  T.DeleteRoleMutation,
  T.DeleteRoleMutationVariables
> = gql`
  mutation DeleteRole($id: UUID!) {
    deleteRole(id: $id) {
      success
    }
  }
`

export const AssignPermissionMutation: TypedDocumentNode<
  T.AssignPermissionMutation,
  T.AssignPermissionMutationVariables
> = gql`
  mutation AssignPermission($roleId: UUID!, $permissions: [String!]!, $replace: Boolean!) {
    assignPermission(roleId: $roleId, permissions: $permissions, replace: $replace) {
      id
      permissions {
        id
        name
      }
    }
  }
`

export const CreatePermissionMutation: TypedDocumentNode<
  T.CreatePermissionMutation,
  T.CreatePermissionMutationVariables
> = gql`
  mutation CreatePermission($input: CreatePermissionInput!) {
    createPermission(input: $input) {
      id
      name
    }
  }
`

export const DeletePermissionMutation: TypedDocumentNode<
  T.DeletePermissionMutation,
  T.DeletePermissionMutationVariables
> = gql`
  mutation DeletePermission($id: UUID!) {
    deletePermission(id: $id) {
      success
    }
  }
`

export const CreateProviderMutation: TypedDocumentNode<
  T.CreateProviderMutation,
  T.CreateProviderMutationVariables
> = gql`
  mutation CreateProvider($input: CreateLLMProviderInput!) {
    createLlmProvider(input: $input) {
      id
    }
  }
`

export const UpdateProviderMutation: TypedDocumentNode<
  T.UpdateProviderMutation,
  T.UpdateProviderMutationVariables
> = gql`
  mutation UpdateProvider($id: UUID!, $input: UpdateLLMProviderInput!) {
    updateLlmProvider(id: $id, input: $input) {
      id
      isActive
      displayName
    }
  }
`

export const DeleteProviderMutation: TypedDocumentNode<
  T.DeleteProviderMutation,
  T.DeleteProviderMutationVariables
> = gql`
  mutation DeleteProvider($id: UUID!) {
    deleteLlmProvider(id: $id) {
      success
    }
  }
`

export const CreateModelMutation: TypedDocumentNode<
  T.CreateModelMutation,
  T.CreateModelMutationVariables
> = gql`
  mutation CreateModel($input: CreateLLMModelInput!) {
    createLlmModel(input: $input) {
      id
    }
  }
`

export const UpdateModelMutation: TypedDocumentNode<
  T.UpdateModelMutation,
  T.UpdateModelMutationVariables
> = gql`
  mutation UpdateModel($id: UUID!, $input: UpdateLLMModelInput!) {
    updateLlmModel(id: $id, input: $input) {
      id
      isActive
    }
  }
`

export const SetDefaultModelMutation: TypedDocumentNode<
  T.SetDefaultModelMutation,
  T.SetDefaultModelMutationVariables
> = gql`
  mutation SetDefaultModel($id: UUID!) {
    setDefaultLlmModel(id: $id) {
      id
      isDefault
    }
  }
`

export const DeleteModelMutation: TypedDocumentNode<
  T.DeleteModelMutation,
  T.DeleteModelMutationVariables
> = gql`
  mutation DeleteModel($id: UUID!) {
    deleteLlmModel(id: $id) {
      success
    }
  }
`

export const CreatePlanMutation: TypedDocumentNode<
  T.CreatePlanMutation,
  T.CreatePlanMutationVariables
> = gql`
  mutation CreatePlan($input: CreatePlanInput!) {
    createPlan(input: $input) {
      id
    }
  }
`

export const UpdatePlanMutation: TypedDocumentNode<
  T.UpdatePlanMutation,
  T.UpdatePlanMutationVariables
> = gql`
  mutation UpdatePlan($id: UUID!, $input: UpdatePlanInput!) {
    updatePlan(id: $id, input: $input) {
      id
    }
  }
`

export const SetPlanActiveMutation: TypedDocumentNode<
  T.ActivatePlanMutation,
  T.ActivatePlanMutationVariables
> = gql`
  mutation ActivatePlan($id: UUID!) {
    activatePlan(id: $id) {
      id
      isActive
    }
  }
`

export const DeactivatePlanMutation: TypedDocumentNode<
  T.DeactivatePlanMutation,
  T.DeactivatePlanMutationVariables
> = gql`
  mutation DeactivatePlan($id: UUID!) {
    deactivatePlan(id: $id) {
      id
      isActive
    }
  }
`

export const DeletePlanMutation: TypedDocumentNode<
  T.DeletePlanMutation,
  T.DeletePlanMutationVariables
> = gql`
  mutation DeletePlan($id: UUID!) {
    deletePlan(id: $id) {
      success
    }
  }
`

export const AdminCancelSubscriptionMutation: TypedDocumentNode<
  T.AdminCancelSubscriptionMutation,
  T.AdminCancelSubscriptionMutationVariables
> = gql`
  mutation AdminCancelSubscription($userId: UUID!, $reason: String!, $immediately: Boolean!) {
    adminCancelSubscription(userId: $userId, reason: $reason, immediately: $immediately) {
      id
      status
    }
  }
`

export const AdminExtendSubscriptionMutation: TypedDocumentNode<
  T.AdminExtendSubscriptionMutation,
  T.AdminExtendSubscriptionMutationVariables
> = gql`
  mutation AdminExtendSubscription($userId: UUID!, $days: Int!, $reason: String!) {
    adminExtendSubscription(userId: $userId, days: $days, reason: $reason) {
      id
      currentPeriodEnd
    }
  }
`

export const RefundPaymentMutation: TypedDocumentNode<
  T.RefundPaymentMutation,
  T.RefundPaymentMutationVariables
> = gql`
  mutation RefundPayment($paymentId: UUID!, $input: RefundInput!, $idempotencyKey: String) {
    refundPayment(paymentId: $paymentId, input: $input, idempotencyKey: $idempotencyKey) {
      id
      status
      amount
    }
  }
`

export const SendNotificationMutation: TypedDocumentNode<
  T.SendNotificationMutation,
  T.SendNotificationMutationVariables
> = gql`
  mutation SendNotification($userId: UUID!, $input: SendNotificationInput!) {
    sendNotification(userId: $userId, input: $input) {
      id
    }
  }
`

export const SendBulkNotificationMutation: TypedDocumentNode<
  T.SendBulkNotificationMutation,
  T.SendBulkNotificationMutationVariables
> = gql`
  mutation SendBulkNotification(
    $input: SendNotificationInput!
    $audience: NotificationAudienceInput
    $idempotencyKey: String
  ) {
    sendBulkNotification(input: $input, audience: $audience, idempotencyKey: $idempotencyKey) {
      idempotencyKey
      created
    }
  }
`

export const ClearCacheMutation: TypedDocumentNode<
  T.ClearCacheMutation,
  T.ClearCacheMutationVariables
> = gql`
  mutation ClearCache($namespace: CacheNamespace!) {
    clearCache(namespace: $namespace)
  }
`
