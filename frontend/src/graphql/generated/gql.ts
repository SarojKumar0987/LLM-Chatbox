/* eslint-disable */
import * as types from './graphql';
import type { TypedDocumentNode as DocumentNode } from '@graphql-typed-document-node/core';

/**
 * Map of all GraphQL operations in the project.
 *
 * This map has several performance disadvantages:
 * 1. It is not tree-shakeable, so it will include all operations in the project.
 * 2. It is not minifiable, so the string of a GraphQL query will be multiple times inside the bundle.
 * 3. It does not support dead code elimination, so it will add unused operations.
 *
 * Therefore it is highly recommended to use the babel or swc plugin for production.
 * Learn more about it here: https://the-guild.dev/graphql/codegen/plugins/presets/preset-client#reducing-bundle-size
 */
type Documents = {
    "\n  fragment MeFields on Me {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    role\n    permissions\n    lastLoginAt\n    createdAt\n  }\n": typeof types.MeFieldsFragmentDoc,
    "\n  fragment ConversationFields on Conversation {\n    id\n    title\n    modelId\n    systemPrompt\n    isArchived\n    isPinned\n    pinnedAt\n    activeMessageId\n    lastMessageAt\n    createdAt\n    updatedAt\n    model {\n      id\n      provider\n      name\n      displayName\n    }\n  }\n": typeof types.ConversationFieldsFragmentDoc,
    "\n  fragment MessageFields on Message {\n    id\n    parentId\n    role\n    status\n    content\n    modelId\n    inputTokens\n    outputTokens\n    finishReason\n    errorMessage\n    durationMs\n    createdAt\n    siblingIds\n    sources {\n      rank\n      documentId\n      fileName\n      pageStart\n      pageEnd\n      snippet\n      score\n    }\n  }\n": typeof types.MessageFieldsFragmentDoc,
    "\n  fragment DocumentFields on Document {\n    id\n    fileName\n    contentType\n    sizeBytes\n    status\n    stage\n    progress\n    errorMessage\n    chunkCount\n    pageCount\n    createdAt\n    updatedAt\n    processedAt\n  }\n": typeof types.DocumentFieldsFragmentDoc,
    "\n  fragment PlanFields on Plan {\n    id\n    code\n    name\n    description\n    price\n    currency\n    billingInterval\n    validity\n    dailyMessageLimit\n    dailyTokenLimit\n    monthlyTokenLimit\n    monthlyCostLimit\n    features\n    modelIds\n    providers\n    isActive\n    sortOrder\n  }\n": typeof types.PlanFieldsFragmentDoc,
    "\n  fragment SubscriptionFields on PlanSubscriptionDetail {\n    id\n    status\n    provider\n    price\n    currency\n    billingInterval\n    currentPeriodStart\n    currentPeriodEnd\n    autoRenew\n    cancelAtPeriodEnd\n    canceledAt\n    endedAt\n    endReason\n    scheduledPlanId\n    renewsSubscriptionId\n    isUnlimited\n    remainingDays\n    createdAt\n    plan {\n      id\n      code\n      name\n      billingInterval\n    }\n  }\n": typeof types.SubscriptionFieldsFragmentDoc,
    "\n  fragment PaymentFields on Payment {\n    id\n    subscriptionId\n    provider\n    purpose\n    amount\n    baseAmount\n    taxAmount\n    amountRefunded\n    currency\n    status\n    method\n    failureReason\n    paidAt\n    createdAt\n  }\n": typeof types.PaymentFieldsFragmentDoc,
    "\n  fragment InvoiceFields on Invoice {\n    id\n    kind\n    invoiceNumber\n    paymentId\n    originalInvoiceId\n    amount\n    taxAmount\n    totalAmount\n    currency\n    status\n    issuedAt\n    createdAt\n  }\n": typeof types.InvoiceFieldsFragmentDoc,
    "\n  fragment RemainingFields on RemainingLimits {\n    messagesLeftToday\n    tokensLeftToday\n    tokensLeftThisPeriod\n    costLeftThisPeriod\n    requestsPerMinute\n    resetsAt\n    periodResetsAt\n  }\n": typeof types.RemainingFieldsFragmentDoc,
    "\n  fragment UserFields on User {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    lastLoginAt\n    createdAt\n    role {\n      id\n      name\n    }\n  }\n": typeof types.UserFieldsFragmentDoc,
    "\n  mutation CreateUser($input: CreateUserInput!) {\n    createUser(input: $input) {\n      ...UserFields\n    }\n  }\n  \n": typeof types.CreateUserDocument,
    "\n  mutation UpdateUser($id: UUID!, $input: UpdateUserInput!) {\n    updateUser(id: $id, input: $input) {\n      ...UserFields\n    }\n  }\n  \n": typeof types.UpdateUserDocument,
    "\n  mutation DeleteUser($id: UUID!) {\n    deleteUser(id: $id) {\n      ...UserFields\n    }\n  }\n  \n": typeof types.DeleteUserDocument,
    "\n  mutation RevokeUserSessions($userId: UUID!) {\n    revokeUserSessions(userId: $userId) {\n      id\n    }\n  }\n": typeof types.RevokeUserSessionsDocument,
    "\n  mutation CreateRole($input: CreateRoleInput!) {\n    createRole(input: $input) {\n      id\n      name\n    }\n  }\n": typeof types.CreateRoleDocument,
    "\n  mutation DeleteRole($id: UUID!) {\n    deleteRole(id: $id) {\n      success\n    }\n  }\n": typeof types.DeleteRoleDocument,
    "\n  mutation AssignPermission($roleId: UUID!, $permissions: [String!]!, $replace: Boolean!) {\n    assignPermission(roleId: $roleId, permissions: $permissions, replace: $replace) {\n      id\n      permissions {\n        id\n        name\n      }\n    }\n  }\n": typeof types.AssignPermissionDocument,
    "\n  mutation CreatePermission($input: CreatePermissionInput!) {\n    createPermission(input: $input) {\n      id\n      name\n    }\n  }\n": typeof types.CreatePermissionDocument,
    "\n  mutation DeletePermission($id: UUID!) {\n    deletePermission(id: $id) {\n      success\n    }\n  }\n": typeof types.DeletePermissionDocument,
    "\n  mutation CreateProvider($input: CreateLLMProviderInput!) {\n    createLlmProvider(input: $input) {\n      id\n    }\n  }\n": typeof types.CreateProviderDocument,
    "\n  mutation UpdateProvider($id: UUID!, $input: UpdateLLMProviderInput!) {\n    updateLlmProvider(id: $id, input: $input) {\n      id\n      isActive\n      displayName\n    }\n  }\n": typeof types.UpdateProviderDocument,
    "\n  mutation DeleteProvider($id: UUID!) {\n    deleteLlmProvider(id: $id) {\n      success\n    }\n  }\n": typeof types.DeleteProviderDocument,
    "\n  mutation CreateModel($input: CreateLLMModelInput!) {\n    createLlmModel(input: $input) {\n      id\n    }\n  }\n": typeof types.CreateModelDocument,
    "\n  mutation UpdateModel($id: UUID!, $input: UpdateLLMModelInput!) {\n    updateLlmModel(id: $id, input: $input) {\n      id\n      isActive\n    }\n  }\n": typeof types.UpdateModelDocument,
    "\n  mutation SetDefaultModel($id: UUID!) {\n    setDefaultLlmModel(id: $id) {\n      id\n      isDefault\n    }\n  }\n": typeof types.SetDefaultModelDocument,
    "\n  mutation DeleteModel($id: UUID!) {\n    deleteLlmModel(id: $id) {\n      success\n    }\n  }\n": typeof types.DeleteModelDocument,
    "\n  mutation CreatePlan($input: CreatePlanInput!) {\n    createPlan(input: $input) {\n      id\n    }\n  }\n": typeof types.CreatePlanDocument,
    "\n  mutation UpdatePlan($id: UUID!, $input: UpdatePlanInput!) {\n    updatePlan(id: $id, input: $input) {\n      id\n    }\n  }\n": typeof types.UpdatePlanDocument,
    "\n  mutation ActivatePlan($id: UUID!) {\n    activatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n": typeof types.ActivatePlanDocument,
    "\n  mutation DeactivatePlan($id: UUID!) {\n    deactivatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n": typeof types.DeactivatePlanDocument,
    "\n  mutation DeletePlan($id: UUID!) {\n    deletePlan(id: $id) {\n      success\n    }\n  }\n": typeof types.DeletePlanDocument,
    "\n  mutation AdminCancelSubscription($userId: UUID!, $reason: String!, $immediately: Boolean!) {\n    adminCancelSubscription(userId: $userId, reason: $reason, immediately: $immediately) {\n      id\n      status\n    }\n  }\n": typeof types.AdminCancelSubscriptionDocument,
    "\n  mutation AdminExtendSubscription($userId: UUID!, $days: Int!, $reason: String!) {\n    adminExtendSubscription(userId: $userId, days: $days, reason: $reason) {\n      id\n      currentPeriodEnd\n    }\n  }\n": typeof types.AdminExtendSubscriptionDocument,
    "\n  mutation RefundPayment($paymentId: UUID!, $input: RefundInput!, $idempotencyKey: String) {\n    refundPayment(paymentId: $paymentId, input: $input, idempotencyKey: $idempotencyKey) {\n      id\n      status\n      amount\n    }\n  }\n": typeof types.RefundPaymentDocument,
    "\n  mutation SendNotification($userId: UUID!, $input: SendNotificationInput!) {\n    sendNotification(userId: $userId, input: $input) {\n      id\n    }\n  }\n": typeof types.SendNotificationDocument,
    "\n  mutation SendBulkNotification(\n    $input: SendNotificationInput!\n    $audience: NotificationAudienceInput\n    $idempotencyKey: String\n  ) {\n    sendBulkNotification(input: $input, audience: $audience, idempotencyKey: $idempotencyKey) {\n      idempotencyKey\n      created\n    }\n  }\n": typeof types.SendBulkNotificationDocument,
    "\n  mutation ClearCache($namespace: CacheNamespace!) {\n    clearCache(namespace: $namespace)\n  }\n": typeof types.ClearCacheDocument,
    "\n  mutation Login($input: LoginInput!) {\n    login(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n": typeof types.LoginDocument,
    "\n  mutation GoogleLogin($idToken: String!) {\n    googleLogin(idToken: $idToken) {\n      accessToken\n      refreshToken\n      expiresIn\n      isNewUser\n    }\n  }\n": typeof types.GoogleLoginDocument,
    "\n  mutation RefreshToken($input: RefreshTokenInput!) {\n    refreshToken(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n": typeof types.RefreshTokenDocument,
    "\n    mutation Register($input: RegisterInput!) {\n      register(input: $input) {\n        id\n        email\n      }\n    }\n  ": typeof types.RegisterDocument,
    "\n  mutation Logout($input: RefreshTokenInput!) {\n    logout(input: $input) {\n      success\n    }\n  }\n": typeof types.LogoutDocument,
    "\n  mutation LogoutAll {\n    logoutAll {\n      success\n      message\n    }\n  }\n": typeof types.LogoutAllDocument,
    "\n  mutation ForgotPassword($input: ForgotPasswordInput!) {\n    forgotPassword(input: $input) {\n      success\n      message\n    }\n  }\n": typeof types.ForgotPasswordDocument,
    "\n  mutation VerifyEmail($token: String!) {\n    verifyEmail(token: $token) {\n      success\n      message\n    }\n  }\n": typeof types.VerifyEmailDocument,
    "\n  mutation RequestEmailVerification {\n    requestEmailVerification {\n      success\n      message\n    }\n  }\n": typeof types.RequestEmailVerificationDocument,
    "\n  mutation ResetPassword($input: ResetPasswordInput!) {\n    resetPassword(input: $input) {\n      success\n      message\n    }\n  }\n": typeof types.ResetPasswordDocument,
    "\n  mutation ChangePassword($input: ChangePasswordInput!) {\n    changePassword(input: $input) {\n      success\n      message\n    }\n  }\n": typeof types.ChangePasswordDocument,
    "\n    mutation UpdateMe($input: UpdateProfileInput!) {\n      updateMe(input: $input) {\n        ...MeFields\n      }\n    }\n    \n  ": typeof types.UpdateMeDocument,
    "\n  mutation MarkNotificationRead($id: UUID!) {\n    markNotificationRead(id: $id) {\n      success\n    }\n  }\n": typeof types.MarkNotificationReadDocument,
    "\n  mutation MarkNotificationUnread($id: UUID!) {\n    markNotificationUnread(id: $id) {\n      success\n    }\n  }\n": typeof types.MarkNotificationUnreadDocument,
    "\n  mutation MarkAllNotificationsRead {\n    markAllNotificationsRead {\n      success\n      message\n    }\n  }\n": typeof types.MarkAllNotificationsReadDocument,
    "\n  mutation CreateConversation($input: CreateConversationInput) {\n    createConversation(input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.CreateConversationDocument,
    "\n  mutation UpdateConversation($id: UUID!, $input: UpdateConversationInput!) {\n    updateConversation(id: $id, input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.UpdateConversationDocument,
    "\n  mutation DeleteConversation($id: UUID!) {\n    deleteConversation(id: $id) {\n      success\n    }\n  }\n": typeof types.DeleteConversationDocument,
    "\n  mutation PinConversation($id: UUID!) {\n    pinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.PinConversationDocument,
    "\n  mutation UnpinConversation($id: UUID!) {\n    unpinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.UnpinConversationDocument,
    "\n  mutation ArchiveConversation($id: UUID!) {\n    archiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.ArchiveConversationDocument,
    "\n  mutation UnarchiveConversation($id: UUID!) {\n    unarchiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.UnarchiveConversationDocument,
    "\n  mutation SetActiveMessage($conversationId: UUID!, $messageId: UUID!) {\n    setActiveMessage(conversationId: $conversationId, messageId: $messageId) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.SetActiveMessageDocument,
    "\n  mutation StopGeneration($conversationId: UUID!, $messageId: UUID!) {\n    stopGeneration(conversationId: $conversationId, messageId: $messageId) {\n      success\n    }\n  }\n": typeof types.StopGenerationDocument,
    "\n  mutation RateMessage($messageId: UUID!, $input: FeedbackInput!) {\n    rateMessage(messageId: $messageId, input: $input) {\n      success\n    }\n  }\n": typeof types.RateMessageDocument,
    "\n  mutation InitializeDocumentUpload($input: InitializeDocumentUploadInput!) {\n    initializeDocumentUpload(input: $input) {\n      documentId\n      method\n      url\n      fields\n      headers\n      maxBytes\n      expiresAt\n    }\n  }\n": typeof types.InitializeDocumentUploadDocument,
    "\n  mutation CompleteDocumentUpload($documentId: UUID!) {\n    completeDocumentUpload(documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n": typeof types.CompleteDocumentUploadDocument,
    "\n  mutation DeleteDocument($id: UUID!) {\n    deleteDocument(id: $id) {\n      success\n    }\n  }\n": typeof types.DeleteDocumentDocument,
    "\n  mutation RetryDocument($id: UUID!) {\n    retryDocumentProcessing(id: $id) {\n      ...DocumentFields\n    }\n  }\n  \n": typeof types.RetryDocumentDocument,
    "\n  mutation AttachDocument($conversationId: UUID!, $documentId: UUID!) {\n    attachDocumentToConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n": typeof types.AttachDocumentDocument,
    "\n  mutation DetachDocument($conversationId: UUID!, $documentId: UUID!) {\n    detachDocumentFromConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n": typeof types.DetachDocumentDocument,
    "\n  mutation ChangePlan($planId: UUID!) {\n    changePlan(planId: $planId) {\n      action\n      subscription {\n        id\n        status\n      }\n    }\n  }\n": typeof types.ChangePlanDocument,
    "\n  mutation CancelSubscription($immediately: Boolean!) {\n    cancelSubscription(immediately: $immediately) {\n      id\n      status\n    }\n  }\n": typeof types.CancelSubscriptionDocument,
    "\n  mutation CancelPendingSubscription {\n    cancelPendingSubscription {\n      id\n      status\n    }\n  }\n": typeof types.CancelPendingSubscriptionDocument,
    "\n  mutation ResumeSubscription {\n    resumeSubscription {\n      id\n      status\n    }\n  }\n": typeof types.ResumeSubscriptionDocument,
    "\n  mutation SetAutoRenew($autoRenew: Boolean!) {\n    setAutoRenew(autoRenew: $autoRenew) {\n      id\n      autoRenew\n    }\n  }\n": typeof types.SetAutoRenewDocument,
    "\n    mutation Checkout($input: CheckoutInput!, $idempotencyKey: String) {\n      checkout(input: $input, idempotencyKey: $idempotencyKey) {\n        paymentId\n        provider\n        orderId\n        status\n        recurring\n        amount\n        baseAmount\n        taxAmount\n        currency\n        clientData\n      }\n    }\n  ": typeof types.CheckoutDocument,
    "\n  mutation RenewalCheckout($input: RenewalCheckoutInput!, $idempotencyKey: String) {\n    renewalCheckout(input: $input, idempotencyKey: $idempotencyKey) {\n      paymentId\n      provider\n      orderId\n      status\n      recurring\n      amount\n      baseAmount\n      taxAmount\n      currency\n      clientData\n    }\n  }\n": typeof types.RenewalCheckoutDocument,
    "\n  mutation VerifyRazorpay($input: RazorpayVerifyInput!) {\n    verifyRazorpayPayment(input: $input) {\n      ...PaymentFields\n    }\n  }\n  \n": typeof types.VerifyRazorpayDocument,
    "\n  mutation ConfirmStripe($sessionId: String!) {\n    confirmStripePayment(sessionId: $sessionId) {\n      ...PaymentFields\n    }\n  }\n  \n": typeof types.ConfirmStripeDocument,
    "\n  mutation CancelPayment($paymentId: UUID!) {\n    cancelPayment(paymentId: $paymentId) {\n      id\n      status\n    }\n  }\n": typeof types.CancelPaymentDocument,
    "\n  mutation SaveBillingProfile($input: BillingProfileInput!) {\n    saveBillingProfile(input: $input) {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n": typeof types.SaveBillingProfileDocument,
    "\n  query AdminDashboard($since: DateTime, $until: DateTime) {\n    adminDashboard(since: $since, until: $until) {\n      since\n      until\n      generatedAt\n      users {\n        total\n        active\n        verified\n        new\n        activeInPeriod\n      }\n      subscriptions {\n        activePaid\n        activeFree\n        pending\n        newPaid\n        byPlan {\n          planCode\n          count\n        }\n      }\n      revenue {\n        currency\n        gross\n        refunded\n        net\n        payments\n      }\n      chat {\n        conversations\n        newConversations\n        messages\n        failedMessages\n      }\n      usage {\n        inputTokens\n        outputTokens\n        totalTokens\n        cost\n        llmCalls\n      }\n      providers {\n        provider\n        llmCalls\n        inputTokens\n        outputTokens\n        cost\n      }\n      api {\n        requests\n        clientErrors\n        serverErrors\n        averageDurationMs\n        graphqlRequests\n      }\n    }\n  }\n": typeof types.AdminDashboardDocument,
    "\n    query UsageStats($days: Int!, $top: Int!) {\n      usageStats(days: $days, top: $top) {\n        since\n        activeUsers\n        messages\n        inputTokens\n        outputTokens\n        cost\n        averageCostPerMessage\n        byModel {\n          model\n          requests\n          inputTokens\n          outputTokens\n          cost\n        }\n        topUsers {\n          userId\n          email\n          messages\n          tokens\n          cost\n        }\n      }\n    }\n  ": typeof types.UsageStatsDocument,
    "\n    query CacheStats {\n      cacheStats {\n        redisOk\n        latencyMs\n        error\n        usedMemory\n        connectedClients\n        keyspaceHits\n        keyspaceMisses\n        processHits\n        processMisses\n        processErrors\n        hitRate\n        keys {\n          group\n          keys\n        }\n      }\n    }\n  ": typeof types.CacheStatsDocument,
    "\n    query AdminUsers($filter: UserFilter, $sort: UserSort, $offset: Int!, $limit: Int!) {\n      users(filter: $filter, sort: $sort, offset: $offset, limit: $limit) {\n        total\n        items {\n          ...UserFields\n        }\n      }\n    }\n    \n  ": typeof types.AdminUsersDocument,
    "\n  query Roles {\n    roles {\n      id\n      name\n      description\n      createdAt\n      permissions {\n        id\n        name\n      }\n    }\n  }\n": typeof types.RolesDocument,
    "\n  query AdminPermissions($search: String, $offset: Int!, $limit: Int!) {\n    permissions(search: $search, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        name\n        description\n        isBuiltIn\n      }\n    }\n  }\n": typeof types.AdminPermissionsDocument,
    "\n  query LlmProviders {\n    llmProviders {\n      id\n      name\n      displayName\n      isActive\n      configured\n      modelCount\n      createdAt\n    }\n  }\n": typeof types.LlmProvidersDocument,
    "\n    query AdminModels($providerId: UUID, $includeInactive: Boolean!) {\n      adminLlmModels(providerId: $providerId, includeInactive: $includeInactive) {\n        id\n        providerId\n        provider\n        name\n        displayName\n        contextWindow\n        maxOutputTokens\n        inputPricePerMillion\n        outputPricePerMillion\n        supportsVision\n        supportsTools\n        supportsTemperature\n        defaultTemperature\n        isDefault\n        settings\n        isActive\n      }\n    }\n  ": typeof types.AdminModelsDocument,
    "\n    query AdminPlans {\n      adminPlans {\n        ...PlanFields\n      }\n    }\n    \n  ": typeof types.AdminPlansDocument,
    "\n  query AdminSubscriptions($filter: AdminSubscriptionFilter, $offset: Int!, $limit: Int!) {\n    adminSubscriptions(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        userId\n        status\n        provider\n        price\n        currency\n        currentPeriodEnd\n        autoRenew\n        cancelAtPeriodEnd\n        endReason\n        createdAt\n        plan {\n          code\n          name\n        }\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": typeof types.AdminSubscriptionsDocument,
    "\n  query AdminPayments(\n    $status: PaymentStatus\n    $provider: PaymentProvider\n    $userId: UUID\n    $since: DateTime\n    $until: DateTime\n    $offset: Int!\n    $limit: Int!\n  ) {\n    adminPayments(\n      status: $status\n      provider: $provider\n      userId: $userId\n      since: $since\n      until: $until\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      items {\n        id\n        userId\n        provider\n        purpose\n        amount\n        amountRefunded\n        currency\n        status\n        method\n        paidAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": typeof types.AdminPaymentsDocument,
    "\n  query Refunds($paymentId: UUID, $offset: Int!, $limit: Int!) {\n    refunds(paymentId: $paymentId, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        paymentId\n        provider\n        amount\n        currency\n        reason\n        status\n        failureReason\n        processedAt\n        createdAt\n      }\n    }\n  }\n": typeof types.RefundsDocument,
    "\n  query AdminInvoices($filter: AdminInvoiceFilter, $offset: Int!, $limit: Int!) {\n    adminInvoices(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n": typeof types.AdminInvoicesDocument,
    "\n  query AdminNotifications($filter: AdminNotificationFilter, $offset: Int!, $limit: Int!) {\n    adminNotifications(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": typeof types.AdminNotificationsDocument,
    "\n  query AuditLogs($filter: AuditLogFilter, $offset: Int!, $limit: Int!) {\n    auditLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        action\n        entityType\n        entityId\n        oldValues\n        newValues\n        ipAddress\n        requestId\n        createdAt\n        actor {\n          id\n          email\n        }\n      }\n    }\n  }\n": typeof types.AuditLogsDocument,
    "\n  query ApiLogs($filter: ApiLogFilter, $offset: Int!, $limit: Int!) {\n    apiLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        method\n        path\n        statusCode\n        durationMs\n        ipAddress\n        requestId\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": typeof types.ApiLogsDocument,
    "\n  query Me {\n    me {\n      ...MeFields\n    }\n  }\n  \n": typeof types.MeDocument,
    "\n  query Notifications($unreadOnly: Boolean!, $offset: Int!, $limit: Int!) {\n    notifications(unreadOnly: $unreadOnly, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n      }\n    }\n  }\n": typeof types.NotificationsDocument,
    "\n    query UnreadCount {\n      notifications(unreadOnly: true, offset: 0, limit: 1) {\n        total\n      }\n    }\n  ": typeof types.UnreadCountDocument,
    "\n  query Models {\n    models {\n      id\n      provider\n      name\n      displayName\n      contextWindow\n      maxOutputTokens\n      supportsVision\n      isDefault\n      available\n    }\n  }\n": typeof types.ModelsDocument,
    "\n  query Conversations(\n    $q: String\n    $archived: Boolean!\n    $pinned: Boolean\n    $offset: Int!\n    $limit: Int!\n  ) {\n    conversations(q: $q, archived: $archived, pinned: $pinned, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...ConversationFields\n      }\n    }\n  }\n  \n": typeof types.ConversationsDocument,
    "\n  query Conversation($id: UUID!) {\n    conversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": typeof types.ConversationDocument,
    "\n  query Messages($conversationId: UUID!, $leafId: UUID, $offset: Int!, $limit: Int!) {\n    messages(conversationId: $conversationId, leafId: $leafId, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...MessageFields\n      }\n    }\n  }\n  \n": typeof types.MessagesDocument,
    "\n  query ConversationDocuments($conversationId: UUID!) {\n    conversationDocuments(conversationId: $conversationId) {\n      ...DocumentFields\n    }\n  }\n  \n": typeof types.ConversationDocumentsDocument,
    "\n  query Documents(\n    $search: String\n    $status: [DocumentStatus!]\n    $sortBy: DocumentSort!\n    $descending: Boolean!\n    $offset: Int!\n    $limit: Int!\n  ) {\n    documents(\n      search: $search\n      status: $status\n      sortBy: $sortBy\n      descending: $descending\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      hasMore\n      items {\n        ...DocumentFields\n      }\n    }\n  }\n  \n": typeof types.DocumentsDocument,
    "\n  query DocumentsCsv {\n    documentsCsv\n  }\n": typeof types.DocumentsCsvDocument,
    "\n  query Entitlements {\n    entitlements {\n      planCode\n      planName\n      subscriptionStatus\n      accessEndsAt\n      allowedModelIds\n      ragEnabled\n      documentUploadEnabled\n      maxDocuments\n      maxFileSizeMb\n      dailyMessageLimit\n      dailyTokenLimit\n      monthlyTokenLimit\n      monthlyCostLimit\n      remaining {\n        ...RemainingFields\n      }\n    }\n  }\n  \n": typeof types.EntitlementsDocument,
    "\n  query RemainingLimits {\n    remainingLimits {\n      ...RemainingFields\n    }\n  }\n  \n": typeof types.RemainingLimitsDocument,
    "\n  query Usage($days: Int!) {\n    usage {\n      planCode\n      planName\n      subscriptionEndsAt\n      dailyMessageLimit\n      messagesToday\n      dailyTokenLimit\n      tokensToday\n      monthlyTokenLimit\n      tokensThisPeriod\n      costToday\n      monthlyCostLimit\n      costThisPeriod\n      periodStart\n      timezone\n      resetsAt\n    }\n    usageHistory(days: $days) {\n      usageDate\n      messageCount\n      inputTokens\n      outputTokens\n      cost\n    }\n  }\n": typeof types.UsageDocument,
    "\n  query Plans {\n    plans {\n      ...PlanFields\n    }\n  }\n  \n": typeof types.PlansDocument,
    "\n  query SubscriptionOverview {\n    currentSubscription {\n      ...SubscriptionFields\n    }\n    pendingSubscription {\n      ...SubscriptionFields\n    }\n  }\n  \n": typeof types.SubscriptionOverviewDocument,
    "\n  query SubscriptionHistory($offset: Int!, $limit: Int!) {\n    subscriptions(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...SubscriptionFields\n      }\n    }\n  }\n  \n": typeof types.SubscriptionHistoryDocument,
    "\n  query Payments($offset: Int!, $limit: Int!) {\n    payments(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...PaymentFields\n      }\n    }\n  }\n  \n": typeof types.PaymentsDocument,
    "\n  query Invoices($offset: Int!, $limit: Int!) {\n    invoices(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n": typeof types.InvoicesDocument,
    "\n  query BillingProfile {\n    billingProfile {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n": typeof types.BillingProfileDocument,
    "\n  fragment ChatEventFields on ChatEvent {\n    __typename\n    ... on MessageStartEvent {\n      conversationId\n      userMessageId\n      assistantMessageId\n      model\n    }\n    ... on SourcesEvent {\n      sources {\n        index\n        documentId\n        fileName\n        pageStart\n        pageEnd\n        snippet\n      }\n    }\n    ... on DeltaEvent {\n      text\n    }\n    ... on DoneEvent {\n      assistantMessageId\n      status\n      finishReason\n      durationMs\n      usage {\n        inputTokens\n        outputTokens\n      }\n    }\n    ... on ErrorEvent {\n      code\n      message\n      assistantMessageId\n    }\n    ... on TitleEvent {\n      conversationId\n      title\n    }\n  }\n": typeof types.ChatEventFieldsFragmentDoc,
    "\n  subscription SendMessage($conversationId: UUID!, $input: SendMessageInput!) {\n    sendMessage(conversationId: $conversationId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n": typeof types.SendMessageDocument,
    "\n  subscription EditMessage($conversationId: UUID!, $messageId: UUID!, $input: EditMessageInput!) {\n    editMessage(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n": typeof types.EditMessageDocument,
    "\n  subscription RegenerateReply($conversationId: UUID!, $messageId: UUID!, $input: RegenerateInput) {\n    regenerateReply(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n": typeof types.RegenerateReplyDocument,
    "\n  subscription DocumentProgress($documentId: UUID!) {\n    documentProgress(documentId: $documentId) {\n      id\n      status\n      stage\n      progress\n      errorMessage\n      chunkCount\n      updatedAt\n    }\n  }\n": typeof types.DocumentProgressDocument,
    "\n  subscription NotificationReceived($since: DateTime) {\n    notificationReceived(since: $since) {\n      id\n      type\n      title\n      body\n      readAt\n      createdAt\n    }\n  }\n": typeof types.NotificationReceivedDocument,
};
const documents: Documents = {
    "\n  fragment MeFields on Me {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    role\n    permissions\n    lastLoginAt\n    createdAt\n  }\n": types.MeFieldsFragmentDoc,
    "\n  fragment ConversationFields on Conversation {\n    id\n    title\n    modelId\n    systemPrompt\n    isArchived\n    isPinned\n    pinnedAt\n    activeMessageId\n    lastMessageAt\n    createdAt\n    updatedAt\n    model {\n      id\n      provider\n      name\n      displayName\n    }\n  }\n": types.ConversationFieldsFragmentDoc,
    "\n  fragment MessageFields on Message {\n    id\n    parentId\n    role\n    status\n    content\n    modelId\n    inputTokens\n    outputTokens\n    finishReason\n    errorMessage\n    durationMs\n    createdAt\n    siblingIds\n    sources {\n      rank\n      documentId\n      fileName\n      pageStart\n      pageEnd\n      snippet\n      score\n    }\n  }\n": types.MessageFieldsFragmentDoc,
    "\n  fragment DocumentFields on Document {\n    id\n    fileName\n    contentType\n    sizeBytes\n    status\n    stage\n    progress\n    errorMessage\n    chunkCount\n    pageCount\n    createdAt\n    updatedAt\n    processedAt\n  }\n": types.DocumentFieldsFragmentDoc,
    "\n  fragment PlanFields on Plan {\n    id\n    code\n    name\n    description\n    price\n    currency\n    billingInterval\n    validity\n    dailyMessageLimit\n    dailyTokenLimit\n    monthlyTokenLimit\n    monthlyCostLimit\n    features\n    modelIds\n    providers\n    isActive\n    sortOrder\n  }\n": types.PlanFieldsFragmentDoc,
    "\n  fragment SubscriptionFields on PlanSubscriptionDetail {\n    id\n    status\n    provider\n    price\n    currency\n    billingInterval\n    currentPeriodStart\n    currentPeriodEnd\n    autoRenew\n    cancelAtPeriodEnd\n    canceledAt\n    endedAt\n    endReason\n    scheduledPlanId\n    renewsSubscriptionId\n    isUnlimited\n    remainingDays\n    createdAt\n    plan {\n      id\n      code\n      name\n      billingInterval\n    }\n  }\n": types.SubscriptionFieldsFragmentDoc,
    "\n  fragment PaymentFields on Payment {\n    id\n    subscriptionId\n    provider\n    purpose\n    amount\n    baseAmount\n    taxAmount\n    amountRefunded\n    currency\n    status\n    method\n    failureReason\n    paidAt\n    createdAt\n  }\n": types.PaymentFieldsFragmentDoc,
    "\n  fragment InvoiceFields on Invoice {\n    id\n    kind\n    invoiceNumber\n    paymentId\n    originalInvoiceId\n    amount\n    taxAmount\n    totalAmount\n    currency\n    status\n    issuedAt\n    createdAt\n  }\n": types.InvoiceFieldsFragmentDoc,
    "\n  fragment RemainingFields on RemainingLimits {\n    messagesLeftToday\n    tokensLeftToday\n    tokensLeftThisPeriod\n    costLeftThisPeriod\n    requestsPerMinute\n    resetsAt\n    periodResetsAt\n  }\n": types.RemainingFieldsFragmentDoc,
    "\n  fragment UserFields on User {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    lastLoginAt\n    createdAt\n    role {\n      id\n      name\n    }\n  }\n": types.UserFieldsFragmentDoc,
    "\n  mutation CreateUser($input: CreateUserInput!) {\n    createUser(input: $input) {\n      ...UserFields\n    }\n  }\n  \n": types.CreateUserDocument,
    "\n  mutation UpdateUser($id: UUID!, $input: UpdateUserInput!) {\n    updateUser(id: $id, input: $input) {\n      ...UserFields\n    }\n  }\n  \n": types.UpdateUserDocument,
    "\n  mutation DeleteUser($id: UUID!) {\n    deleteUser(id: $id) {\n      ...UserFields\n    }\n  }\n  \n": types.DeleteUserDocument,
    "\n  mutation RevokeUserSessions($userId: UUID!) {\n    revokeUserSessions(userId: $userId) {\n      id\n    }\n  }\n": types.RevokeUserSessionsDocument,
    "\n  mutation CreateRole($input: CreateRoleInput!) {\n    createRole(input: $input) {\n      id\n      name\n    }\n  }\n": types.CreateRoleDocument,
    "\n  mutation DeleteRole($id: UUID!) {\n    deleteRole(id: $id) {\n      success\n    }\n  }\n": types.DeleteRoleDocument,
    "\n  mutation AssignPermission($roleId: UUID!, $permissions: [String!]!, $replace: Boolean!) {\n    assignPermission(roleId: $roleId, permissions: $permissions, replace: $replace) {\n      id\n      permissions {\n        id\n        name\n      }\n    }\n  }\n": types.AssignPermissionDocument,
    "\n  mutation CreatePermission($input: CreatePermissionInput!) {\n    createPermission(input: $input) {\n      id\n      name\n    }\n  }\n": types.CreatePermissionDocument,
    "\n  mutation DeletePermission($id: UUID!) {\n    deletePermission(id: $id) {\n      success\n    }\n  }\n": types.DeletePermissionDocument,
    "\n  mutation CreateProvider($input: CreateLLMProviderInput!) {\n    createLlmProvider(input: $input) {\n      id\n    }\n  }\n": types.CreateProviderDocument,
    "\n  mutation UpdateProvider($id: UUID!, $input: UpdateLLMProviderInput!) {\n    updateLlmProvider(id: $id, input: $input) {\n      id\n      isActive\n      displayName\n    }\n  }\n": types.UpdateProviderDocument,
    "\n  mutation DeleteProvider($id: UUID!) {\n    deleteLlmProvider(id: $id) {\n      success\n    }\n  }\n": types.DeleteProviderDocument,
    "\n  mutation CreateModel($input: CreateLLMModelInput!) {\n    createLlmModel(input: $input) {\n      id\n    }\n  }\n": types.CreateModelDocument,
    "\n  mutation UpdateModel($id: UUID!, $input: UpdateLLMModelInput!) {\n    updateLlmModel(id: $id, input: $input) {\n      id\n      isActive\n    }\n  }\n": types.UpdateModelDocument,
    "\n  mutation SetDefaultModel($id: UUID!) {\n    setDefaultLlmModel(id: $id) {\n      id\n      isDefault\n    }\n  }\n": types.SetDefaultModelDocument,
    "\n  mutation DeleteModel($id: UUID!) {\n    deleteLlmModel(id: $id) {\n      success\n    }\n  }\n": types.DeleteModelDocument,
    "\n  mutation CreatePlan($input: CreatePlanInput!) {\n    createPlan(input: $input) {\n      id\n    }\n  }\n": types.CreatePlanDocument,
    "\n  mutation UpdatePlan($id: UUID!, $input: UpdatePlanInput!) {\n    updatePlan(id: $id, input: $input) {\n      id\n    }\n  }\n": types.UpdatePlanDocument,
    "\n  mutation ActivatePlan($id: UUID!) {\n    activatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n": types.ActivatePlanDocument,
    "\n  mutation DeactivatePlan($id: UUID!) {\n    deactivatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n": types.DeactivatePlanDocument,
    "\n  mutation DeletePlan($id: UUID!) {\n    deletePlan(id: $id) {\n      success\n    }\n  }\n": types.DeletePlanDocument,
    "\n  mutation AdminCancelSubscription($userId: UUID!, $reason: String!, $immediately: Boolean!) {\n    adminCancelSubscription(userId: $userId, reason: $reason, immediately: $immediately) {\n      id\n      status\n    }\n  }\n": types.AdminCancelSubscriptionDocument,
    "\n  mutation AdminExtendSubscription($userId: UUID!, $days: Int!, $reason: String!) {\n    adminExtendSubscription(userId: $userId, days: $days, reason: $reason) {\n      id\n      currentPeriodEnd\n    }\n  }\n": types.AdminExtendSubscriptionDocument,
    "\n  mutation RefundPayment($paymentId: UUID!, $input: RefundInput!, $idempotencyKey: String) {\n    refundPayment(paymentId: $paymentId, input: $input, idempotencyKey: $idempotencyKey) {\n      id\n      status\n      amount\n    }\n  }\n": types.RefundPaymentDocument,
    "\n  mutation SendNotification($userId: UUID!, $input: SendNotificationInput!) {\n    sendNotification(userId: $userId, input: $input) {\n      id\n    }\n  }\n": types.SendNotificationDocument,
    "\n  mutation SendBulkNotification(\n    $input: SendNotificationInput!\n    $audience: NotificationAudienceInput\n    $idempotencyKey: String\n  ) {\n    sendBulkNotification(input: $input, audience: $audience, idempotencyKey: $idempotencyKey) {\n      idempotencyKey\n      created\n    }\n  }\n": types.SendBulkNotificationDocument,
    "\n  mutation ClearCache($namespace: CacheNamespace!) {\n    clearCache(namespace: $namespace)\n  }\n": types.ClearCacheDocument,
    "\n  mutation Login($input: LoginInput!) {\n    login(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n": types.LoginDocument,
    "\n  mutation GoogleLogin($idToken: String!) {\n    googleLogin(idToken: $idToken) {\n      accessToken\n      refreshToken\n      expiresIn\n      isNewUser\n    }\n  }\n": types.GoogleLoginDocument,
    "\n  mutation RefreshToken($input: RefreshTokenInput!) {\n    refreshToken(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n": types.RefreshTokenDocument,
    "\n    mutation Register($input: RegisterInput!) {\n      register(input: $input) {\n        id\n        email\n      }\n    }\n  ": types.RegisterDocument,
    "\n  mutation Logout($input: RefreshTokenInput!) {\n    logout(input: $input) {\n      success\n    }\n  }\n": types.LogoutDocument,
    "\n  mutation LogoutAll {\n    logoutAll {\n      success\n      message\n    }\n  }\n": types.LogoutAllDocument,
    "\n  mutation ForgotPassword($input: ForgotPasswordInput!) {\n    forgotPassword(input: $input) {\n      success\n      message\n    }\n  }\n": types.ForgotPasswordDocument,
    "\n  mutation VerifyEmail($token: String!) {\n    verifyEmail(token: $token) {\n      success\n      message\n    }\n  }\n": types.VerifyEmailDocument,
    "\n  mutation RequestEmailVerification {\n    requestEmailVerification {\n      success\n      message\n    }\n  }\n": types.RequestEmailVerificationDocument,
    "\n  mutation ResetPassword($input: ResetPasswordInput!) {\n    resetPassword(input: $input) {\n      success\n      message\n    }\n  }\n": types.ResetPasswordDocument,
    "\n  mutation ChangePassword($input: ChangePasswordInput!) {\n    changePassword(input: $input) {\n      success\n      message\n    }\n  }\n": types.ChangePasswordDocument,
    "\n    mutation UpdateMe($input: UpdateProfileInput!) {\n      updateMe(input: $input) {\n        ...MeFields\n      }\n    }\n    \n  ": types.UpdateMeDocument,
    "\n  mutation MarkNotificationRead($id: UUID!) {\n    markNotificationRead(id: $id) {\n      success\n    }\n  }\n": types.MarkNotificationReadDocument,
    "\n  mutation MarkNotificationUnread($id: UUID!) {\n    markNotificationUnread(id: $id) {\n      success\n    }\n  }\n": types.MarkNotificationUnreadDocument,
    "\n  mutation MarkAllNotificationsRead {\n    markAllNotificationsRead {\n      success\n      message\n    }\n  }\n": types.MarkAllNotificationsReadDocument,
    "\n  mutation CreateConversation($input: CreateConversationInput) {\n    createConversation(input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n": types.CreateConversationDocument,
    "\n  mutation UpdateConversation($id: UUID!, $input: UpdateConversationInput!) {\n    updateConversation(id: $id, input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n": types.UpdateConversationDocument,
    "\n  mutation DeleteConversation($id: UUID!) {\n    deleteConversation(id: $id) {\n      success\n    }\n  }\n": types.DeleteConversationDocument,
    "\n  mutation PinConversation($id: UUID!) {\n    pinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": types.PinConversationDocument,
    "\n  mutation UnpinConversation($id: UUID!) {\n    unpinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": types.UnpinConversationDocument,
    "\n  mutation ArchiveConversation($id: UUID!) {\n    archiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": types.ArchiveConversationDocument,
    "\n  mutation UnarchiveConversation($id: UUID!) {\n    unarchiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": types.UnarchiveConversationDocument,
    "\n  mutation SetActiveMessage($conversationId: UUID!, $messageId: UUID!) {\n    setActiveMessage(conversationId: $conversationId, messageId: $messageId) {\n      ...ConversationFields\n    }\n  }\n  \n": types.SetActiveMessageDocument,
    "\n  mutation StopGeneration($conversationId: UUID!, $messageId: UUID!) {\n    stopGeneration(conversationId: $conversationId, messageId: $messageId) {\n      success\n    }\n  }\n": types.StopGenerationDocument,
    "\n  mutation RateMessage($messageId: UUID!, $input: FeedbackInput!) {\n    rateMessage(messageId: $messageId, input: $input) {\n      success\n    }\n  }\n": types.RateMessageDocument,
    "\n  mutation InitializeDocumentUpload($input: InitializeDocumentUploadInput!) {\n    initializeDocumentUpload(input: $input) {\n      documentId\n      method\n      url\n      fields\n      headers\n      maxBytes\n      expiresAt\n    }\n  }\n": types.InitializeDocumentUploadDocument,
    "\n  mutation CompleteDocumentUpload($documentId: UUID!) {\n    completeDocumentUpload(documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n": types.CompleteDocumentUploadDocument,
    "\n  mutation DeleteDocument($id: UUID!) {\n    deleteDocument(id: $id) {\n      success\n    }\n  }\n": types.DeleteDocumentDocument,
    "\n  mutation RetryDocument($id: UUID!) {\n    retryDocumentProcessing(id: $id) {\n      ...DocumentFields\n    }\n  }\n  \n": types.RetryDocumentDocument,
    "\n  mutation AttachDocument($conversationId: UUID!, $documentId: UUID!) {\n    attachDocumentToConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n": types.AttachDocumentDocument,
    "\n  mutation DetachDocument($conversationId: UUID!, $documentId: UUID!) {\n    detachDocumentFromConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n": types.DetachDocumentDocument,
    "\n  mutation ChangePlan($planId: UUID!) {\n    changePlan(planId: $planId) {\n      action\n      subscription {\n        id\n        status\n      }\n    }\n  }\n": types.ChangePlanDocument,
    "\n  mutation CancelSubscription($immediately: Boolean!) {\n    cancelSubscription(immediately: $immediately) {\n      id\n      status\n    }\n  }\n": types.CancelSubscriptionDocument,
    "\n  mutation CancelPendingSubscription {\n    cancelPendingSubscription {\n      id\n      status\n    }\n  }\n": types.CancelPendingSubscriptionDocument,
    "\n  mutation ResumeSubscription {\n    resumeSubscription {\n      id\n      status\n    }\n  }\n": types.ResumeSubscriptionDocument,
    "\n  mutation SetAutoRenew($autoRenew: Boolean!) {\n    setAutoRenew(autoRenew: $autoRenew) {\n      id\n      autoRenew\n    }\n  }\n": types.SetAutoRenewDocument,
    "\n    mutation Checkout($input: CheckoutInput!, $idempotencyKey: String) {\n      checkout(input: $input, idempotencyKey: $idempotencyKey) {\n        paymentId\n        provider\n        orderId\n        status\n        recurring\n        amount\n        baseAmount\n        taxAmount\n        currency\n        clientData\n      }\n    }\n  ": types.CheckoutDocument,
    "\n  mutation RenewalCheckout($input: RenewalCheckoutInput!, $idempotencyKey: String) {\n    renewalCheckout(input: $input, idempotencyKey: $idempotencyKey) {\n      paymentId\n      provider\n      orderId\n      status\n      recurring\n      amount\n      baseAmount\n      taxAmount\n      currency\n      clientData\n    }\n  }\n": types.RenewalCheckoutDocument,
    "\n  mutation VerifyRazorpay($input: RazorpayVerifyInput!) {\n    verifyRazorpayPayment(input: $input) {\n      ...PaymentFields\n    }\n  }\n  \n": types.VerifyRazorpayDocument,
    "\n  mutation ConfirmStripe($sessionId: String!) {\n    confirmStripePayment(sessionId: $sessionId) {\n      ...PaymentFields\n    }\n  }\n  \n": types.ConfirmStripeDocument,
    "\n  mutation CancelPayment($paymentId: UUID!) {\n    cancelPayment(paymentId: $paymentId) {\n      id\n      status\n    }\n  }\n": types.CancelPaymentDocument,
    "\n  mutation SaveBillingProfile($input: BillingProfileInput!) {\n    saveBillingProfile(input: $input) {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n": types.SaveBillingProfileDocument,
    "\n  query AdminDashboard($since: DateTime, $until: DateTime) {\n    adminDashboard(since: $since, until: $until) {\n      since\n      until\n      generatedAt\n      users {\n        total\n        active\n        verified\n        new\n        activeInPeriod\n      }\n      subscriptions {\n        activePaid\n        activeFree\n        pending\n        newPaid\n        byPlan {\n          planCode\n          count\n        }\n      }\n      revenue {\n        currency\n        gross\n        refunded\n        net\n        payments\n      }\n      chat {\n        conversations\n        newConversations\n        messages\n        failedMessages\n      }\n      usage {\n        inputTokens\n        outputTokens\n        totalTokens\n        cost\n        llmCalls\n      }\n      providers {\n        provider\n        llmCalls\n        inputTokens\n        outputTokens\n        cost\n      }\n      api {\n        requests\n        clientErrors\n        serverErrors\n        averageDurationMs\n        graphqlRequests\n      }\n    }\n  }\n": types.AdminDashboardDocument,
    "\n    query UsageStats($days: Int!, $top: Int!) {\n      usageStats(days: $days, top: $top) {\n        since\n        activeUsers\n        messages\n        inputTokens\n        outputTokens\n        cost\n        averageCostPerMessage\n        byModel {\n          model\n          requests\n          inputTokens\n          outputTokens\n          cost\n        }\n        topUsers {\n          userId\n          email\n          messages\n          tokens\n          cost\n        }\n      }\n    }\n  ": types.UsageStatsDocument,
    "\n    query CacheStats {\n      cacheStats {\n        redisOk\n        latencyMs\n        error\n        usedMemory\n        connectedClients\n        keyspaceHits\n        keyspaceMisses\n        processHits\n        processMisses\n        processErrors\n        hitRate\n        keys {\n          group\n          keys\n        }\n      }\n    }\n  ": types.CacheStatsDocument,
    "\n    query AdminUsers($filter: UserFilter, $sort: UserSort, $offset: Int!, $limit: Int!) {\n      users(filter: $filter, sort: $sort, offset: $offset, limit: $limit) {\n        total\n        items {\n          ...UserFields\n        }\n      }\n    }\n    \n  ": types.AdminUsersDocument,
    "\n  query Roles {\n    roles {\n      id\n      name\n      description\n      createdAt\n      permissions {\n        id\n        name\n      }\n    }\n  }\n": types.RolesDocument,
    "\n  query AdminPermissions($search: String, $offset: Int!, $limit: Int!) {\n    permissions(search: $search, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        name\n        description\n        isBuiltIn\n      }\n    }\n  }\n": types.AdminPermissionsDocument,
    "\n  query LlmProviders {\n    llmProviders {\n      id\n      name\n      displayName\n      isActive\n      configured\n      modelCount\n      createdAt\n    }\n  }\n": types.LlmProvidersDocument,
    "\n    query AdminModels($providerId: UUID, $includeInactive: Boolean!) {\n      adminLlmModels(providerId: $providerId, includeInactive: $includeInactive) {\n        id\n        providerId\n        provider\n        name\n        displayName\n        contextWindow\n        maxOutputTokens\n        inputPricePerMillion\n        outputPricePerMillion\n        supportsVision\n        supportsTools\n        supportsTemperature\n        defaultTemperature\n        isDefault\n        settings\n        isActive\n      }\n    }\n  ": types.AdminModelsDocument,
    "\n    query AdminPlans {\n      adminPlans {\n        ...PlanFields\n      }\n    }\n    \n  ": types.AdminPlansDocument,
    "\n  query AdminSubscriptions($filter: AdminSubscriptionFilter, $offset: Int!, $limit: Int!) {\n    adminSubscriptions(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        userId\n        status\n        provider\n        price\n        currency\n        currentPeriodEnd\n        autoRenew\n        cancelAtPeriodEnd\n        endReason\n        createdAt\n        plan {\n          code\n          name\n        }\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": types.AdminSubscriptionsDocument,
    "\n  query AdminPayments(\n    $status: PaymentStatus\n    $provider: PaymentProvider\n    $userId: UUID\n    $since: DateTime\n    $until: DateTime\n    $offset: Int!\n    $limit: Int!\n  ) {\n    adminPayments(\n      status: $status\n      provider: $provider\n      userId: $userId\n      since: $since\n      until: $until\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      items {\n        id\n        userId\n        provider\n        purpose\n        amount\n        amountRefunded\n        currency\n        status\n        method\n        paidAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": types.AdminPaymentsDocument,
    "\n  query Refunds($paymentId: UUID, $offset: Int!, $limit: Int!) {\n    refunds(paymentId: $paymentId, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        paymentId\n        provider\n        amount\n        currency\n        reason\n        status\n        failureReason\n        processedAt\n        createdAt\n      }\n    }\n  }\n": types.RefundsDocument,
    "\n  query AdminInvoices($filter: AdminInvoiceFilter, $offset: Int!, $limit: Int!) {\n    adminInvoices(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n": types.AdminInvoicesDocument,
    "\n  query AdminNotifications($filter: AdminNotificationFilter, $offset: Int!, $limit: Int!) {\n    adminNotifications(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": types.AdminNotificationsDocument,
    "\n  query AuditLogs($filter: AuditLogFilter, $offset: Int!, $limit: Int!) {\n    auditLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        action\n        entityType\n        entityId\n        oldValues\n        newValues\n        ipAddress\n        requestId\n        createdAt\n        actor {\n          id\n          email\n        }\n      }\n    }\n  }\n": types.AuditLogsDocument,
    "\n  query ApiLogs($filter: ApiLogFilter, $offset: Int!, $limit: Int!) {\n    apiLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        method\n        path\n        statusCode\n        durationMs\n        ipAddress\n        requestId\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n": types.ApiLogsDocument,
    "\n  query Me {\n    me {\n      ...MeFields\n    }\n  }\n  \n": types.MeDocument,
    "\n  query Notifications($unreadOnly: Boolean!, $offset: Int!, $limit: Int!) {\n    notifications(unreadOnly: $unreadOnly, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n      }\n    }\n  }\n": types.NotificationsDocument,
    "\n    query UnreadCount {\n      notifications(unreadOnly: true, offset: 0, limit: 1) {\n        total\n      }\n    }\n  ": types.UnreadCountDocument,
    "\n  query Models {\n    models {\n      id\n      provider\n      name\n      displayName\n      contextWindow\n      maxOutputTokens\n      supportsVision\n      isDefault\n      available\n    }\n  }\n": types.ModelsDocument,
    "\n  query Conversations(\n    $q: String\n    $archived: Boolean!\n    $pinned: Boolean\n    $offset: Int!\n    $limit: Int!\n  ) {\n    conversations(q: $q, archived: $archived, pinned: $pinned, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...ConversationFields\n      }\n    }\n  }\n  \n": types.ConversationsDocument,
    "\n  query Conversation($id: UUID!) {\n    conversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n": types.ConversationDocument,
    "\n  query Messages($conversationId: UUID!, $leafId: UUID, $offset: Int!, $limit: Int!) {\n    messages(conversationId: $conversationId, leafId: $leafId, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...MessageFields\n      }\n    }\n  }\n  \n": types.MessagesDocument,
    "\n  query ConversationDocuments($conversationId: UUID!) {\n    conversationDocuments(conversationId: $conversationId) {\n      ...DocumentFields\n    }\n  }\n  \n": types.ConversationDocumentsDocument,
    "\n  query Documents(\n    $search: String\n    $status: [DocumentStatus!]\n    $sortBy: DocumentSort!\n    $descending: Boolean!\n    $offset: Int!\n    $limit: Int!\n  ) {\n    documents(\n      search: $search\n      status: $status\n      sortBy: $sortBy\n      descending: $descending\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      hasMore\n      items {\n        ...DocumentFields\n      }\n    }\n  }\n  \n": types.DocumentsDocument,
    "\n  query DocumentsCsv {\n    documentsCsv\n  }\n": types.DocumentsCsvDocument,
    "\n  query Entitlements {\n    entitlements {\n      planCode\n      planName\n      subscriptionStatus\n      accessEndsAt\n      allowedModelIds\n      ragEnabled\n      documentUploadEnabled\n      maxDocuments\n      maxFileSizeMb\n      dailyMessageLimit\n      dailyTokenLimit\n      monthlyTokenLimit\n      monthlyCostLimit\n      remaining {\n        ...RemainingFields\n      }\n    }\n  }\n  \n": types.EntitlementsDocument,
    "\n  query RemainingLimits {\n    remainingLimits {\n      ...RemainingFields\n    }\n  }\n  \n": types.RemainingLimitsDocument,
    "\n  query Usage($days: Int!) {\n    usage {\n      planCode\n      planName\n      subscriptionEndsAt\n      dailyMessageLimit\n      messagesToday\n      dailyTokenLimit\n      tokensToday\n      monthlyTokenLimit\n      tokensThisPeriod\n      costToday\n      monthlyCostLimit\n      costThisPeriod\n      periodStart\n      timezone\n      resetsAt\n    }\n    usageHistory(days: $days) {\n      usageDate\n      messageCount\n      inputTokens\n      outputTokens\n      cost\n    }\n  }\n": types.UsageDocument,
    "\n  query Plans {\n    plans {\n      ...PlanFields\n    }\n  }\n  \n": types.PlansDocument,
    "\n  query SubscriptionOverview {\n    currentSubscription {\n      ...SubscriptionFields\n    }\n    pendingSubscription {\n      ...SubscriptionFields\n    }\n  }\n  \n": types.SubscriptionOverviewDocument,
    "\n  query SubscriptionHistory($offset: Int!, $limit: Int!) {\n    subscriptions(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...SubscriptionFields\n      }\n    }\n  }\n  \n": types.SubscriptionHistoryDocument,
    "\n  query Payments($offset: Int!, $limit: Int!) {\n    payments(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...PaymentFields\n      }\n    }\n  }\n  \n": types.PaymentsDocument,
    "\n  query Invoices($offset: Int!, $limit: Int!) {\n    invoices(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n": types.InvoicesDocument,
    "\n  query BillingProfile {\n    billingProfile {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n": types.BillingProfileDocument,
    "\n  fragment ChatEventFields on ChatEvent {\n    __typename\n    ... on MessageStartEvent {\n      conversationId\n      userMessageId\n      assistantMessageId\n      model\n    }\n    ... on SourcesEvent {\n      sources {\n        index\n        documentId\n        fileName\n        pageStart\n        pageEnd\n        snippet\n      }\n    }\n    ... on DeltaEvent {\n      text\n    }\n    ... on DoneEvent {\n      assistantMessageId\n      status\n      finishReason\n      durationMs\n      usage {\n        inputTokens\n        outputTokens\n      }\n    }\n    ... on ErrorEvent {\n      code\n      message\n      assistantMessageId\n    }\n    ... on TitleEvent {\n      conversationId\n      title\n    }\n  }\n": types.ChatEventFieldsFragmentDoc,
    "\n  subscription SendMessage($conversationId: UUID!, $input: SendMessageInput!) {\n    sendMessage(conversationId: $conversationId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n": types.SendMessageDocument,
    "\n  subscription EditMessage($conversationId: UUID!, $messageId: UUID!, $input: EditMessageInput!) {\n    editMessage(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n": types.EditMessageDocument,
    "\n  subscription RegenerateReply($conversationId: UUID!, $messageId: UUID!, $input: RegenerateInput) {\n    regenerateReply(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n": types.RegenerateReplyDocument,
    "\n  subscription DocumentProgress($documentId: UUID!) {\n    documentProgress(documentId: $documentId) {\n      id\n      status\n      stage\n      progress\n      errorMessage\n      chunkCount\n      updatedAt\n    }\n  }\n": types.DocumentProgressDocument,
    "\n  subscription NotificationReceived($since: DateTime) {\n    notificationReceived(since: $since) {\n      id\n      type\n      title\n      body\n      readAt\n      createdAt\n    }\n  }\n": types.NotificationReceivedDocument,
};

/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 *
 *
 * @example
 * ```ts
 * const query = graphql(`query GetUser($id: ID!) { user(id: $id) { name } }`);
 * ```
 *
 * The query argument is unknown!
 * Please regenerate the types.
 */
export function graphql(source: string): unknown;

/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment MeFields on Me {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    role\n    permissions\n    lastLoginAt\n    createdAt\n  }\n"): (typeof documents)["\n  fragment MeFields on Me {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    role\n    permissions\n    lastLoginAt\n    createdAt\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment ConversationFields on Conversation {\n    id\n    title\n    modelId\n    systemPrompt\n    isArchived\n    isPinned\n    pinnedAt\n    activeMessageId\n    lastMessageAt\n    createdAt\n    updatedAt\n    model {\n      id\n      provider\n      name\n      displayName\n    }\n  }\n"): (typeof documents)["\n  fragment ConversationFields on Conversation {\n    id\n    title\n    modelId\n    systemPrompt\n    isArchived\n    isPinned\n    pinnedAt\n    activeMessageId\n    lastMessageAt\n    createdAt\n    updatedAt\n    model {\n      id\n      provider\n      name\n      displayName\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment MessageFields on Message {\n    id\n    parentId\n    role\n    status\n    content\n    modelId\n    inputTokens\n    outputTokens\n    finishReason\n    errorMessage\n    durationMs\n    createdAt\n    siblingIds\n    sources {\n      rank\n      documentId\n      fileName\n      pageStart\n      pageEnd\n      snippet\n      score\n    }\n  }\n"): (typeof documents)["\n  fragment MessageFields on Message {\n    id\n    parentId\n    role\n    status\n    content\n    modelId\n    inputTokens\n    outputTokens\n    finishReason\n    errorMessage\n    durationMs\n    createdAt\n    siblingIds\n    sources {\n      rank\n      documentId\n      fileName\n      pageStart\n      pageEnd\n      snippet\n      score\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment DocumentFields on Document {\n    id\n    fileName\n    contentType\n    sizeBytes\n    status\n    stage\n    progress\n    errorMessage\n    chunkCount\n    pageCount\n    createdAt\n    updatedAt\n    processedAt\n  }\n"): (typeof documents)["\n  fragment DocumentFields on Document {\n    id\n    fileName\n    contentType\n    sizeBytes\n    status\n    stage\n    progress\n    errorMessage\n    chunkCount\n    pageCount\n    createdAt\n    updatedAt\n    processedAt\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment PlanFields on Plan {\n    id\n    code\n    name\n    description\n    price\n    currency\n    billingInterval\n    validity\n    dailyMessageLimit\n    dailyTokenLimit\n    monthlyTokenLimit\n    monthlyCostLimit\n    features\n    modelIds\n    providers\n    isActive\n    sortOrder\n  }\n"): (typeof documents)["\n  fragment PlanFields on Plan {\n    id\n    code\n    name\n    description\n    price\n    currency\n    billingInterval\n    validity\n    dailyMessageLimit\n    dailyTokenLimit\n    monthlyTokenLimit\n    monthlyCostLimit\n    features\n    modelIds\n    providers\n    isActive\n    sortOrder\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment SubscriptionFields on PlanSubscriptionDetail {\n    id\n    status\n    provider\n    price\n    currency\n    billingInterval\n    currentPeriodStart\n    currentPeriodEnd\n    autoRenew\n    cancelAtPeriodEnd\n    canceledAt\n    endedAt\n    endReason\n    scheduledPlanId\n    renewsSubscriptionId\n    isUnlimited\n    remainingDays\n    createdAt\n    plan {\n      id\n      code\n      name\n      billingInterval\n    }\n  }\n"): (typeof documents)["\n  fragment SubscriptionFields on PlanSubscriptionDetail {\n    id\n    status\n    provider\n    price\n    currency\n    billingInterval\n    currentPeriodStart\n    currentPeriodEnd\n    autoRenew\n    cancelAtPeriodEnd\n    canceledAt\n    endedAt\n    endReason\n    scheduledPlanId\n    renewsSubscriptionId\n    isUnlimited\n    remainingDays\n    createdAt\n    plan {\n      id\n      code\n      name\n      billingInterval\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment PaymentFields on Payment {\n    id\n    subscriptionId\n    provider\n    purpose\n    amount\n    baseAmount\n    taxAmount\n    amountRefunded\n    currency\n    status\n    method\n    failureReason\n    paidAt\n    createdAt\n  }\n"): (typeof documents)["\n  fragment PaymentFields on Payment {\n    id\n    subscriptionId\n    provider\n    purpose\n    amount\n    baseAmount\n    taxAmount\n    amountRefunded\n    currency\n    status\n    method\n    failureReason\n    paidAt\n    createdAt\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment InvoiceFields on Invoice {\n    id\n    kind\n    invoiceNumber\n    paymentId\n    originalInvoiceId\n    amount\n    taxAmount\n    totalAmount\n    currency\n    status\n    issuedAt\n    createdAt\n  }\n"): (typeof documents)["\n  fragment InvoiceFields on Invoice {\n    id\n    kind\n    invoiceNumber\n    paymentId\n    originalInvoiceId\n    amount\n    taxAmount\n    totalAmount\n    currency\n    status\n    issuedAt\n    createdAt\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment RemainingFields on RemainingLimits {\n    messagesLeftToday\n    tokensLeftToday\n    tokensLeftThisPeriod\n    costLeftThisPeriod\n    requestsPerMinute\n    resetsAt\n    periodResetsAt\n  }\n"): (typeof documents)["\n  fragment RemainingFields on RemainingLimits {\n    messagesLeftToday\n    tokensLeftToday\n    tokensLeftThisPeriod\n    costLeftThisPeriod\n    requestsPerMinute\n    resetsAt\n    periodResetsAt\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment UserFields on User {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    lastLoginAt\n    createdAt\n    role {\n      id\n      name\n    }\n  }\n"): (typeof documents)["\n  fragment UserFields on User {\n    id\n    email\n    fullName\n    isActive\n    isVerified\n    lastLoginAt\n    createdAt\n    role {\n      id\n      name\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreateUser($input: CreateUserInput!) {\n    createUser(input: $input) {\n      ...UserFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation CreateUser($input: CreateUserInput!) {\n    createUser(input: $input) {\n      ...UserFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UpdateUser($id: UUID!, $input: UpdateUserInput!) {\n    updateUser(id: $id, input: $input) {\n      ...UserFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation UpdateUser($id: UUID!, $input: UpdateUserInput!) {\n    updateUser(id: $id, input: $input) {\n      ...UserFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeleteUser($id: UUID!) {\n    deleteUser(id: $id) {\n      ...UserFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation DeleteUser($id: UUID!) {\n    deleteUser(id: $id) {\n      ...UserFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RevokeUserSessions($userId: UUID!) {\n    revokeUserSessions(userId: $userId) {\n      id\n    }\n  }\n"): (typeof documents)["\n  mutation RevokeUserSessions($userId: UUID!) {\n    revokeUserSessions(userId: $userId) {\n      id\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreateRole($input: CreateRoleInput!) {\n    createRole(input: $input) {\n      id\n      name\n    }\n  }\n"): (typeof documents)["\n  mutation CreateRole($input: CreateRoleInput!) {\n    createRole(input: $input) {\n      id\n      name\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeleteRole($id: UUID!) {\n    deleteRole(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeleteRole($id: UUID!) {\n    deleteRole(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation AssignPermission($roleId: UUID!, $permissions: [String!]!, $replace: Boolean!) {\n    assignPermission(roleId: $roleId, permissions: $permissions, replace: $replace) {\n      id\n      permissions {\n        id\n        name\n      }\n    }\n  }\n"): (typeof documents)["\n  mutation AssignPermission($roleId: UUID!, $permissions: [String!]!, $replace: Boolean!) {\n    assignPermission(roleId: $roleId, permissions: $permissions, replace: $replace) {\n      id\n      permissions {\n        id\n        name\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreatePermission($input: CreatePermissionInput!) {\n    createPermission(input: $input) {\n      id\n      name\n    }\n  }\n"): (typeof documents)["\n  mutation CreatePermission($input: CreatePermissionInput!) {\n    createPermission(input: $input) {\n      id\n      name\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeletePermission($id: UUID!) {\n    deletePermission(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeletePermission($id: UUID!) {\n    deletePermission(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreateProvider($input: CreateLLMProviderInput!) {\n    createLlmProvider(input: $input) {\n      id\n    }\n  }\n"): (typeof documents)["\n  mutation CreateProvider($input: CreateLLMProviderInput!) {\n    createLlmProvider(input: $input) {\n      id\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UpdateProvider($id: UUID!, $input: UpdateLLMProviderInput!) {\n    updateLlmProvider(id: $id, input: $input) {\n      id\n      isActive\n      displayName\n    }\n  }\n"): (typeof documents)["\n  mutation UpdateProvider($id: UUID!, $input: UpdateLLMProviderInput!) {\n    updateLlmProvider(id: $id, input: $input) {\n      id\n      isActive\n      displayName\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeleteProvider($id: UUID!) {\n    deleteLlmProvider(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeleteProvider($id: UUID!) {\n    deleteLlmProvider(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreateModel($input: CreateLLMModelInput!) {\n    createLlmModel(input: $input) {\n      id\n    }\n  }\n"): (typeof documents)["\n  mutation CreateModel($input: CreateLLMModelInput!) {\n    createLlmModel(input: $input) {\n      id\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UpdateModel($id: UUID!, $input: UpdateLLMModelInput!) {\n    updateLlmModel(id: $id, input: $input) {\n      id\n      isActive\n    }\n  }\n"): (typeof documents)["\n  mutation UpdateModel($id: UUID!, $input: UpdateLLMModelInput!) {\n    updateLlmModel(id: $id, input: $input) {\n      id\n      isActive\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation SetDefaultModel($id: UUID!) {\n    setDefaultLlmModel(id: $id) {\n      id\n      isDefault\n    }\n  }\n"): (typeof documents)["\n  mutation SetDefaultModel($id: UUID!) {\n    setDefaultLlmModel(id: $id) {\n      id\n      isDefault\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeleteModel($id: UUID!) {\n    deleteLlmModel(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeleteModel($id: UUID!) {\n    deleteLlmModel(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreatePlan($input: CreatePlanInput!) {\n    createPlan(input: $input) {\n      id\n    }\n  }\n"): (typeof documents)["\n  mutation CreatePlan($input: CreatePlanInput!) {\n    createPlan(input: $input) {\n      id\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UpdatePlan($id: UUID!, $input: UpdatePlanInput!) {\n    updatePlan(id: $id, input: $input) {\n      id\n    }\n  }\n"): (typeof documents)["\n  mutation UpdatePlan($id: UUID!, $input: UpdatePlanInput!) {\n    updatePlan(id: $id, input: $input) {\n      id\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ActivatePlan($id: UUID!) {\n    activatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n"): (typeof documents)["\n  mutation ActivatePlan($id: UUID!) {\n    activatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeactivatePlan($id: UUID!) {\n    deactivatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n"): (typeof documents)["\n  mutation DeactivatePlan($id: UUID!) {\n    deactivatePlan(id: $id) {\n      id\n      isActive\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeletePlan($id: UUID!) {\n    deletePlan(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeletePlan($id: UUID!) {\n    deletePlan(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation AdminCancelSubscription($userId: UUID!, $reason: String!, $immediately: Boolean!) {\n    adminCancelSubscription(userId: $userId, reason: $reason, immediately: $immediately) {\n      id\n      status\n    }\n  }\n"): (typeof documents)["\n  mutation AdminCancelSubscription($userId: UUID!, $reason: String!, $immediately: Boolean!) {\n    adminCancelSubscription(userId: $userId, reason: $reason, immediately: $immediately) {\n      id\n      status\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation AdminExtendSubscription($userId: UUID!, $days: Int!, $reason: String!) {\n    adminExtendSubscription(userId: $userId, days: $days, reason: $reason) {\n      id\n      currentPeriodEnd\n    }\n  }\n"): (typeof documents)["\n  mutation AdminExtendSubscription($userId: UUID!, $days: Int!, $reason: String!) {\n    adminExtendSubscription(userId: $userId, days: $days, reason: $reason) {\n      id\n      currentPeriodEnd\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RefundPayment($paymentId: UUID!, $input: RefundInput!, $idempotencyKey: String) {\n    refundPayment(paymentId: $paymentId, input: $input, idempotencyKey: $idempotencyKey) {\n      id\n      status\n      amount\n    }\n  }\n"): (typeof documents)["\n  mutation RefundPayment($paymentId: UUID!, $input: RefundInput!, $idempotencyKey: String) {\n    refundPayment(paymentId: $paymentId, input: $input, idempotencyKey: $idempotencyKey) {\n      id\n      status\n      amount\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation SendNotification($userId: UUID!, $input: SendNotificationInput!) {\n    sendNotification(userId: $userId, input: $input) {\n      id\n    }\n  }\n"): (typeof documents)["\n  mutation SendNotification($userId: UUID!, $input: SendNotificationInput!) {\n    sendNotification(userId: $userId, input: $input) {\n      id\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation SendBulkNotification(\n    $input: SendNotificationInput!\n    $audience: NotificationAudienceInput\n    $idempotencyKey: String\n  ) {\n    sendBulkNotification(input: $input, audience: $audience, idempotencyKey: $idempotencyKey) {\n      idempotencyKey\n      created\n    }\n  }\n"): (typeof documents)["\n  mutation SendBulkNotification(\n    $input: SendNotificationInput!\n    $audience: NotificationAudienceInput\n    $idempotencyKey: String\n  ) {\n    sendBulkNotification(input: $input, audience: $audience, idempotencyKey: $idempotencyKey) {\n      idempotencyKey\n      created\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ClearCache($namespace: CacheNamespace!) {\n    clearCache(namespace: $namespace)\n  }\n"): (typeof documents)["\n  mutation ClearCache($namespace: CacheNamespace!) {\n    clearCache(namespace: $namespace)\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation Login($input: LoginInput!) {\n    login(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n"): (typeof documents)["\n  mutation Login($input: LoginInput!) {\n    login(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation GoogleLogin($idToken: String!) {\n    googleLogin(idToken: $idToken) {\n      accessToken\n      refreshToken\n      expiresIn\n      isNewUser\n    }\n  }\n"): (typeof documents)["\n  mutation GoogleLogin($idToken: String!) {\n    googleLogin(idToken: $idToken) {\n      accessToken\n      refreshToken\n      expiresIn\n      isNewUser\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RefreshToken($input: RefreshTokenInput!) {\n    refreshToken(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n"): (typeof documents)["\n  mutation RefreshToken($input: RefreshTokenInput!) {\n    refreshToken(input: $input) {\n      accessToken\n      refreshToken\n      expiresIn\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    mutation Register($input: RegisterInput!) {\n      register(input: $input) {\n        id\n        email\n      }\n    }\n  "): (typeof documents)["\n    mutation Register($input: RegisterInput!) {\n      register(input: $input) {\n        id\n        email\n      }\n    }\n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation Logout($input: RefreshTokenInput!) {\n    logout(input: $input) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation Logout($input: RefreshTokenInput!) {\n    logout(input: $input) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation LogoutAll {\n    logoutAll {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation LogoutAll {\n    logoutAll {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ForgotPassword($input: ForgotPasswordInput!) {\n    forgotPassword(input: $input) {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation ForgotPassword($input: ForgotPasswordInput!) {\n    forgotPassword(input: $input) {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation VerifyEmail($token: String!) {\n    verifyEmail(token: $token) {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation VerifyEmail($token: String!) {\n    verifyEmail(token: $token) {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RequestEmailVerification {\n    requestEmailVerification {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation RequestEmailVerification {\n    requestEmailVerification {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ResetPassword($input: ResetPasswordInput!) {\n    resetPassword(input: $input) {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation ResetPassword($input: ResetPasswordInput!) {\n    resetPassword(input: $input) {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ChangePassword($input: ChangePasswordInput!) {\n    changePassword(input: $input) {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation ChangePassword($input: ChangePasswordInput!) {\n    changePassword(input: $input) {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    mutation UpdateMe($input: UpdateProfileInput!) {\n      updateMe(input: $input) {\n        ...MeFields\n      }\n    }\n    \n  "): (typeof documents)["\n    mutation UpdateMe($input: UpdateProfileInput!) {\n      updateMe(input: $input) {\n        ...MeFields\n      }\n    }\n    \n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation MarkNotificationRead($id: UUID!) {\n    markNotificationRead(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation MarkNotificationRead($id: UUID!) {\n    markNotificationRead(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation MarkNotificationUnread($id: UUID!) {\n    markNotificationUnread(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation MarkNotificationUnread($id: UUID!) {\n    markNotificationUnread(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation MarkAllNotificationsRead {\n    markAllNotificationsRead {\n      success\n      message\n    }\n  }\n"): (typeof documents)["\n  mutation MarkAllNotificationsRead {\n    markAllNotificationsRead {\n      success\n      message\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CreateConversation($input: CreateConversationInput) {\n    createConversation(input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation CreateConversation($input: CreateConversationInput) {\n    createConversation(input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UpdateConversation($id: UUID!, $input: UpdateConversationInput!) {\n    updateConversation(id: $id, input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation UpdateConversation($id: UUID!, $input: UpdateConversationInput!) {\n    updateConversation(id: $id, input: $input) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeleteConversation($id: UUID!) {\n    deleteConversation(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeleteConversation($id: UUID!) {\n    deleteConversation(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation PinConversation($id: UUID!) {\n    pinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation PinConversation($id: UUID!) {\n    pinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UnpinConversation($id: UUID!) {\n    unpinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation UnpinConversation($id: UUID!) {\n    unpinConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ArchiveConversation($id: UUID!) {\n    archiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation ArchiveConversation($id: UUID!) {\n    archiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation UnarchiveConversation($id: UUID!) {\n    unarchiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation UnarchiveConversation($id: UUID!) {\n    unarchiveConversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation SetActiveMessage($conversationId: UUID!, $messageId: UUID!) {\n    setActiveMessage(conversationId: $conversationId, messageId: $messageId) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation SetActiveMessage($conversationId: UUID!, $messageId: UUID!) {\n    setActiveMessage(conversationId: $conversationId, messageId: $messageId) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation StopGeneration($conversationId: UUID!, $messageId: UUID!) {\n    stopGeneration(conversationId: $conversationId, messageId: $messageId) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation StopGeneration($conversationId: UUID!, $messageId: UUID!) {\n    stopGeneration(conversationId: $conversationId, messageId: $messageId) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RateMessage($messageId: UUID!, $input: FeedbackInput!) {\n    rateMessage(messageId: $messageId, input: $input) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation RateMessage($messageId: UUID!, $input: FeedbackInput!) {\n    rateMessage(messageId: $messageId, input: $input) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation InitializeDocumentUpload($input: InitializeDocumentUploadInput!) {\n    initializeDocumentUpload(input: $input) {\n      documentId\n      method\n      url\n      fields\n      headers\n      maxBytes\n      expiresAt\n    }\n  }\n"): (typeof documents)["\n  mutation InitializeDocumentUpload($input: InitializeDocumentUploadInput!) {\n    initializeDocumentUpload(input: $input) {\n      documentId\n      method\n      url\n      fields\n      headers\n      maxBytes\n      expiresAt\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CompleteDocumentUpload($documentId: UUID!) {\n    completeDocumentUpload(documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation CompleteDocumentUpload($documentId: UUID!) {\n    completeDocumentUpload(documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DeleteDocument($id: UUID!) {\n    deleteDocument(id: $id) {\n      success\n    }\n  }\n"): (typeof documents)["\n  mutation DeleteDocument($id: UUID!) {\n    deleteDocument(id: $id) {\n      success\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RetryDocument($id: UUID!) {\n    retryDocumentProcessing(id: $id) {\n      ...DocumentFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation RetryDocument($id: UUID!) {\n    retryDocumentProcessing(id: $id) {\n      ...DocumentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation AttachDocument($conversationId: UUID!, $documentId: UUID!) {\n    attachDocumentToConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation AttachDocument($conversationId: UUID!, $documentId: UUID!) {\n    attachDocumentToConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation DetachDocument($conversationId: UUID!, $documentId: UUID!) {\n    detachDocumentFromConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation DetachDocument($conversationId: UUID!, $documentId: UUID!) {\n    detachDocumentFromConversation(conversationId: $conversationId, documentId: $documentId) {\n      ...DocumentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ChangePlan($planId: UUID!) {\n    changePlan(planId: $planId) {\n      action\n      subscription {\n        id\n        status\n      }\n    }\n  }\n"): (typeof documents)["\n  mutation ChangePlan($planId: UUID!) {\n    changePlan(planId: $planId) {\n      action\n      subscription {\n        id\n        status\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CancelSubscription($immediately: Boolean!) {\n    cancelSubscription(immediately: $immediately) {\n      id\n      status\n    }\n  }\n"): (typeof documents)["\n  mutation CancelSubscription($immediately: Boolean!) {\n    cancelSubscription(immediately: $immediately) {\n      id\n      status\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CancelPendingSubscription {\n    cancelPendingSubscription {\n      id\n      status\n    }\n  }\n"): (typeof documents)["\n  mutation CancelPendingSubscription {\n    cancelPendingSubscription {\n      id\n      status\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ResumeSubscription {\n    resumeSubscription {\n      id\n      status\n    }\n  }\n"): (typeof documents)["\n  mutation ResumeSubscription {\n    resumeSubscription {\n      id\n      status\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation SetAutoRenew($autoRenew: Boolean!) {\n    setAutoRenew(autoRenew: $autoRenew) {\n      id\n      autoRenew\n    }\n  }\n"): (typeof documents)["\n  mutation SetAutoRenew($autoRenew: Boolean!) {\n    setAutoRenew(autoRenew: $autoRenew) {\n      id\n      autoRenew\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    mutation Checkout($input: CheckoutInput!, $idempotencyKey: String) {\n      checkout(input: $input, idempotencyKey: $idempotencyKey) {\n        paymentId\n        provider\n        orderId\n        status\n        recurring\n        amount\n        baseAmount\n        taxAmount\n        currency\n        clientData\n      }\n    }\n  "): (typeof documents)["\n    mutation Checkout($input: CheckoutInput!, $idempotencyKey: String) {\n      checkout(input: $input, idempotencyKey: $idempotencyKey) {\n        paymentId\n        provider\n        orderId\n        status\n        recurring\n        amount\n        baseAmount\n        taxAmount\n        currency\n        clientData\n      }\n    }\n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation RenewalCheckout($input: RenewalCheckoutInput!, $idempotencyKey: String) {\n    renewalCheckout(input: $input, idempotencyKey: $idempotencyKey) {\n      paymentId\n      provider\n      orderId\n      status\n      recurring\n      amount\n      baseAmount\n      taxAmount\n      currency\n      clientData\n    }\n  }\n"): (typeof documents)["\n  mutation RenewalCheckout($input: RenewalCheckoutInput!, $idempotencyKey: String) {\n    renewalCheckout(input: $input, idempotencyKey: $idempotencyKey) {\n      paymentId\n      provider\n      orderId\n      status\n      recurring\n      amount\n      baseAmount\n      taxAmount\n      currency\n      clientData\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation VerifyRazorpay($input: RazorpayVerifyInput!) {\n    verifyRazorpayPayment(input: $input) {\n      ...PaymentFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation VerifyRazorpay($input: RazorpayVerifyInput!) {\n    verifyRazorpayPayment(input: $input) {\n      ...PaymentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation ConfirmStripe($sessionId: String!) {\n    confirmStripePayment(sessionId: $sessionId) {\n      ...PaymentFields\n    }\n  }\n  \n"): (typeof documents)["\n  mutation ConfirmStripe($sessionId: String!) {\n    confirmStripePayment(sessionId: $sessionId) {\n      ...PaymentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation CancelPayment($paymentId: UUID!) {\n    cancelPayment(paymentId: $paymentId) {\n      id\n      status\n    }\n  }\n"): (typeof documents)["\n  mutation CancelPayment($paymentId: UUID!) {\n    cancelPayment(paymentId: $paymentId) {\n      id\n      status\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  mutation SaveBillingProfile($input: BillingProfileInput!) {\n    saveBillingProfile(input: $input) {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n"): (typeof documents)["\n  mutation SaveBillingProfile($input: BillingProfileInput!) {\n    saveBillingProfile(input: $input) {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AdminDashboard($since: DateTime, $until: DateTime) {\n    adminDashboard(since: $since, until: $until) {\n      since\n      until\n      generatedAt\n      users {\n        total\n        active\n        verified\n        new\n        activeInPeriod\n      }\n      subscriptions {\n        activePaid\n        activeFree\n        pending\n        newPaid\n        byPlan {\n          planCode\n          count\n        }\n      }\n      revenue {\n        currency\n        gross\n        refunded\n        net\n        payments\n      }\n      chat {\n        conversations\n        newConversations\n        messages\n        failedMessages\n      }\n      usage {\n        inputTokens\n        outputTokens\n        totalTokens\n        cost\n        llmCalls\n      }\n      providers {\n        provider\n        llmCalls\n        inputTokens\n        outputTokens\n        cost\n      }\n      api {\n        requests\n        clientErrors\n        serverErrors\n        averageDurationMs\n        graphqlRequests\n      }\n    }\n  }\n"): (typeof documents)["\n  query AdminDashboard($since: DateTime, $until: DateTime) {\n    adminDashboard(since: $since, until: $until) {\n      since\n      until\n      generatedAt\n      users {\n        total\n        active\n        verified\n        new\n        activeInPeriod\n      }\n      subscriptions {\n        activePaid\n        activeFree\n        pending\n        newPaid\n        byPlan {\n          planCode\n          count\n        }\n      }\n      revenue {\n        currency\n        gross\n        refunded\n        net\n        payments\n      }\n      chat {\n        conversations\n        newConversations\n        messages\n        failedMessages\n      }\n      usage {\n        inputTokens\n        outputTokens\n        totalTokens\n        cost\n        llmCalls\n      }\n      providers {\n        provider\n        llmCalls\n        inputTokens\n        outputTokens\n        cost\n      }\n      api {\n        requests\n        clientErrors\n        serverErrors\n        averageDurationMs\n        graphqlRequests\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    query UsageStats($days: Int!, $top: Int!) {\n      usageStats(days: $days, top: $top) {\n        since\n        activeUsers\n        messages\n        inputTokens\n        outputTokens\n        cost\n        averageCostPerMessage\n        byModel {\n          model\n          requests\n          inputTokens\n          outputTokens\n          cost\n        }\n        topUsers {\n          userId\n          email\n          messages\n          tokens\n          cost\n        }\n      }\n    }\n  "): (typeof documents)["\n    query UsageStats($days: Int!, $top: Int!) {\n      usageStats(days: $days, top: $top) {\n        since\n        activeUsers\n        messages\n        inputTokens\n        outputTokens\n        cost\n        averageCostPerMessage\n        byModel {\n          model\n          requests\n          inputTokens\n          outputTokens\n          cost\n        }\n        topUsers {\n          userId\n          email\n          messages\n          tokens\n          cost\n        }\n      }\n    }\n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    query CacheStats {\n      cacheStats {\n        redisOk\n        latencyMs\n        error\n        usedMemory\n        connectedClients\n        keyspaceHits\n        keyspaceMisses\n        processHits\n        processMisses\n        processErrors\n        hitRate\n        keys {\n          group\n          keys\n        }\n      }\n    }\n  "): (typeof documents)["\n    query CacheStats {\n      cacheStats {\n        redisOk\n        latencyMs\n        error\n        usedMemory\n        connectedClients\n        keyspaceHits\n        keyspaceMisses\n        processHits\n        processMisses\n        processErrors\n        hitRate\n        keys {\n          group\n          keys\n        }\n      }\n    }\n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    query AdminUsers($filter: UserFilter, $sort: UserSort, $offset: Int!, $limit: Int!) {\n      users(filter: $filter, sort: $sort, offset: $offset, limit: $limit) {\n        total\n        items {\n          ...UserFields\n        }\n      }\n    }\n    \n  "): (typeof documents)["\n    query AdminUsers($filter: UserFilter, $sort: UserSort, $offset: Int!, $limit: Int!) {\n      users(filter: $filter, sort: $sort, offset: $offset, limit: $limit) {\n        total\n        items {\n          ...UserFields\n        }\n      }\n    }\n    \n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Roles {\n    roles {\n      id\n      name\n      description\n      createdAt\n      permissions {\n        id\n        name\n      }\n    }\n  }\n"): (typeof documents)["\n  query Roles {\n    roles {\n      id\n      name\n      description\n      createdAt\n      permissions {\n        id\n        name\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AdminPermissions($search: String, $offset: Int!, $limit: Int!) {\n    permissions(search: $search, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        name\n        description\n        isBuiltIn\n      }\n    }\n  }\n"): (typeof documents)["\n  query AdminPermissions($search: String, $offset: Int!, $limit: Int!) {\n    permissions(search: $search, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        name\n        description\n        isBuiltIn\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query LlmProviders {\n    llmProviders {\n      id\n      name\n      displayName\n      isActive\n      configured\n      modelCount\n      createdAt\n    }\n  }\n"): (typeof documents)["\n  query LlmProviders {\n    llmProviders {\n      id\n      name\n      displayName\n      isActive\n      configured\n      modelCount\n      createdAt\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    query AdminModels($providerId: UUID, $includeInactive: Boolean!) {\n      adminLlmModels(providerId: $providerId, includeInactive: $includeInactive) {\n        id\n        providerId\n        provider\n        name\n        displayName\n        contextWindow\n        maxOutputTokens\n        inputPricePerMillion\n        outputPricePerMillion\n        supportsVision\n        supportsTools\n        supportsTemperature\n        defaultTemperature\n        isDefault\n        settings\n        isActive\n      }\n    }\n  "): (typeof documents)["\n    query AdminModels($providerId: UUID, $includeInactive: Boolean!) {\n      adminLlmModels(providerId: $providerId, includeInactive: $includeInactive) {\n        id\n        providerId\n        provider\n        name\n        displayName\n        contextWindow\n        maxOutputTokens\n        inputPricePerMillion\n        outputPricePerMillion\n        supportsVision\n        supportsTools\n        supportsTemperature\n        defaultTemperature\n        isDefault\n        settings\n        isActive\n      }\n    }\n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    query AdminPlans {\n      adminPlans {\n        ...PlanFields\n      }\n    }\n    \n  "): (typeof documents)["\n    query AdminPlans {\n      adminPlans {\n        ...PlanFields\n      }\n    }\n    \n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AdminSubscriptions($filter: AdminSubscriptionFilter, $offset: Int!, $limit: Int!) {\n    adminSubscriptions(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        userId\n        status\n        provider\n        price\n        currency\n        currentPeriodEnd\n        autoRenew\n        cancelAtPeriodEnd\n        endReason\n        createdAt\n        plan {\n          code\n          name\n        }\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"): (typeof documents)["\n  query AdminSubscriptions($filter: AdminSubscriptionFilter, $offset: Int!, $limit: Int!) {\n    adminSubscriptions(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        userId\n        status\n        provider\n        price\n        currency\n        currentPeriodEnd\n        autoRenew\n        cancelAtPeriodEnd\n        endReason\n        createdAt\n        plan {\n          code\n          name\n        }\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AdminPayments(\n    $status: PaymentStatus\n    $provider: PaymentProvider\n    $userId: UUID\n    $since: DateTime\n    $until: DateTime\n    $offset: Int!\n    $limit: Int!\n  ) {\n    adminPayments(\n      status: $status\n      provider: $provider\n      userId: $userId\n      since: $since\n      until: $until\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      items {\n        id\n        userId\n        provider\n        purpose\n        amount\n        amountRefunded\n        currency\n        status\n        method\n        paidAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"): (typeof documents)["\n  query AdminPayments(\n    $status: PaymentStatus\n    $provider: PaymentProvider\n    $userId: UUID\n    $since: DateTime\n    $until: DateTime\n    $offset: Int!\n    $limit: Int!\n  ) {\n    adminPayments(\n      status: $status\n      provider: $provider\n      userId: $userId\n      since: $since\n      until: $until\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      items {\n        id\n        userId\n        provider\n        purpose\n        amount\n        amountRefunded\n        currency\n        status\n        method\n        paidAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Refunds($paymentId: UUID, $offset: Int!, $limit: Int!) {\n    refunds(paymentId: $paymentId, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        paymentId\n        provider\n        amount\n        currency\n        reason\n        status\n        failureReason\n        processedAt\n        createdAt\n      }\n    }\n  }\n"): (typeof documents)["\n  query Refunds($paymentId: UUID, $offset: Int!, $limit: Int!) {\n    refunds(paymentId: $paymentId, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        paymentId\n        provider\n        amount\n        currency\n        reason\n        status\n        failureReason\n        processedAt\n        createdAt\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AdminInvoices($filter: AdminInvoiceFilter, $offset: Int!, $limit: Int!) {\n    adminInvoices(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query AdminInvoices($filter: AdminInvoiceFilter, $offset: Int!, $limit: Int!) {\n    adminInvoices(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AdminNotifications($filter: AdminNotificationFilter, $offset: Int!, $limit: Int!) {\n    adminNotifications(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"): (typeof documents)["\n  query AdminNotifications($filter: AdminNotificationFilter, $offset: Int!, $limit: Int!) {\n    adminNotifications(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query AuditLogs($filter: AuditLogFilter, $offset: Int!, $limit: Int!) {\n    auditLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        action\n        entityType\n        entityId\n        oldValues\n        newValues\n        ipAddress\n        requestId\n        createdAt\n        actor {\n          id\n          email\n        }\n      }\n    }\n  }\n"): (typeof documents)["\n  query AuditLogs($filter: AuditLogFilter, $offset: Int!, $limit: Int!) {\n    auditLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        action\n        entityType\n        entityId\n        oldValues\n        newValues\n        ipAddress\n        requestId\n        createdAt\n        actor {\n          id\n          email\n        }\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query ApiLogs($filter: ApiLogFilter, $offset: Int!, $limit: Int!) {\n    apiLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        method\n        path\n        statusCode\n        durationMs\n        ipAddress\n        requestId\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"): (typeof documents)["\n  query ApiLogs($filter: ApiLogFilter, $offset: Int!, $limit: Int!) {\n    apiLogs(filter: $filter, offset: $offset, limit: $limit) {\n      total\n      items {\n        id\n        method\n        path\n        statusCode\n        durationMs\n        ipAddress\n        requestId\n        createdAt\n        user {\n          id\n          email\n        }\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Me {\n    me {\n      ...MeFields\n    }\n  }\n  \n"): (typeof documents)["\n  query Me {\n    me {\n      ...MeFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Notifications($unreadOnly: Boolean!, $offset: Int!, $limit: Int!) {\n    notifications(unreadOnly: $unreadOnly, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n      }\n    }\n  }\n"): (typeof documents)["\n  query Notifications($unreadOnly: Boolean!, $offset: Int!, $limit: Int!) {\n    notifications(unreadOnly: $unreadOnly, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        id\n        type\n        title\n        body\n        readAt\n        createdAt\n      }\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n    query UnreadCount {\n      notifications(unreadOnly: true, offset: 0, limit: 1) {\n        total\n      }\n    }\n  "): (typeof documents)["\n    query UnreadCount {\n      notifications(unreadOnly: true, offset: 0, limit: 1) {\n        total\n      }\n    }\n  "];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Models {\n    models {\n      id\n      provider\n      name\n      displayName\n      contextWindow\n      maxOutputTokens\n      supportsVision\n      isDefault\n      available\n    }\n  }\n"): (typeof documents)["\n  query Models {\n    models {\n      id\n      provider\n      name\n      displayName\n      contextWindow\n      maxOutputTokens\n      supportsVision\n      isDefault\n      available\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Conversations(\n    $q: String\n    $archived: Boolean!\n    $pinned: Boolean\n    $offset: Int!\n    $limit: Int!\n  ) {\n    conversations(q: $q, archived: $archived, pinned: $pinned, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...ConversationFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query Conversations(\n    $q: String\n    $archived: Boolean!\n    $pinned: Boolean\n    $offset: Int!\n    $limit: Int!\n  ) {\n    conversations(q: $q, archived: $archived, pinned: $pinned, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...ConversationFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Conversation($id: UUID!) {\n    conversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"): (typeof documents)["\n  query Conversation($id: UUID!) {\n    conversation(id: $id) {\n      ...ConversationFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Messages($conversationId: UUID!, $leafId: UUID, $offset: Int!, $limit: Int!) {\n    messages(conversationId: $conversationId, leafId: $leafId, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...MessageFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query Messages($conversationId: UUID!, $leafId: UUID, $offset: Int!, $limit: Int!) {\n    messages(conversationId: $conversationId, leafId: $leafId, offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...MessageFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query ConversationDocuments($conversationId: UUID!) {\n    conversationDocuments(conversationId: $conversationId) {\n      ...DocumentFields\n    }\n  }\n  \n"): (typeof documents)["\n  query ConversationDocuments($conversationId: UUID!) {\n    conversationDocuments(conversationId: $conversationId) {\n      ...DocumentFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Documents(\n    $search: String\n    $status: [DocumentStatus!]\n    $sortBy: DocumentSort!\n    $descending: Boolean!\n    $offset: Int!\n    $limit: Int!\n  ) {\n    documents(\n      search: $search\n      status: $status\n      sortBy: $sortBy\n      descending: $descending\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      hasMore\n      items {\n        ...DocumentFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query Documents(\n    $search: String\n    $status: [DocumentStatus!]\n    $sortBy: DocumentSort!\n    $descending: Boolean!\n    $offset: Int!\n    $limit: Int!\n  ) {\n    documents(\n      search: $search\n      status: $status\n      sortBy: $sortBy\n      descending: $descending\n      offset: $offset\n      limit: $limit\n    ) {\n      total\n      hasMore\n      items {\n        ...DocumentFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query DocumentsCsv {\n    documentsCsv\n  }\n"): (typeof documents)["\n  query DocumentsCsv {\n    documentsCsv\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Entitlements {\n    entitlements {\n      planCode\n      planName\n      subscriptionStatus\n      accessEndsAt\n      allowedModelIds\n      ragEnabled\n      documentUploadEnabled\n      maxDocuments\n      maxFileSizeMb\n      dailyMessageLimit\n      dailyTokenLimit\n      monthlyTokenLimit\n      monthlyCostLimit\n      remaining {\n        ...RemainingFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query Entitlements {\n    entitlements {\n      planCode\n      planName\n      subscriptionStatus\n      accessEndsAt\n      allowedModelIds\n      ragEnabled\n      documentUploadEnabled\n      maxDocuments\n      maxFileSizeMb\n      dailyMessageLimit\n      dailyTokenLimit\n      monthlyTokenLimit\n      monthlyCostLimit\n      remaining {\n        ...RemainingFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query RemainingLimits {\n    remainingLimits {\n      ...RemainingFields\n    }\n  }\n  \n"): (typeof documents)["\n  query RemainingLimits {\n    remainingLimits {\n      ...RemainingFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Usage($days: Int!) {\n    usage {\n      planCode\n      planName\n      subscriptionEndsAt\n      dailyMessageLimit\n      messagesToday\n      dailyTokenLimit\n      tokensToday\n      monthlyTokenLimit\n      tokensThisPeriod\n      costToday\n      monthlyCostLimit\n      costThisPeriod\n      periodStart\n      timezone\n      resetsAt\n    }\n    usageHistory(days: $days) {\n      usageDate\n      messageCount\n      inputTokens\n      outputTokens\n      cost\n    }\n  }\n"): (typeof documents)["\n  query Usage($days: Int!) {\n    usage {\n      planCode\n      planName\n      subscriptionEndsAt\n      dailyMessageLimit\n      messagesToday\n      dailyTokenLimit\n      tokensToday\n      monthlyTokenLimit\n      tokensThisPeriod\n      costToday\n      monthlyCostLimit\n      costThisPeriod\n      periodStart\n      timezone\n      resetsAt\n    }\n    usageHistory(days: $days) {\n      usageDate\n      messageCount\n      inputTokens\n      outputTokens\n      cost\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Plans {\n    plans {\n      ...PlanFields\n    }\n  }\n  \n"): (typeof documents)["\n  query Plans {\n    plans {\n      ...PlanFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query SubscriptionOverview {\n    currentSubscription {\n      ...SubscriptionFields\n    }\n    pendingSubscription {\n      ...SubscriptionFields\n    }\n  }\n  \n"): (typeof documents)["\n  query SubscriptionOverview {\n    currentSubscription {\n      ...SubscriptionFields\n    }\n    pendingSubscription {\n      ...SubscriptionFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query SubscriptionHistory($offset: Int!, $limit: Int!) {\n    subscriptions(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...SubscriptionFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query SubscriptionHistory($offset: Int!, $limit: Int!) {\n    subscriptions(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...SubscriptionFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Payments($offset: Int!, $limit: Int!) {\n    payments(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...PaymentFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query Payments($offset: Int!, $limit: Int!) {\n    payments(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...PaymentFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query Invoices($offset: Int!, $limit: Int!) {\n    invoices(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n"): (typeof documents)["\n  query Invoices($offset: Int!, $limit: Int!) {\n    invoices(offset: $offset, limit: $limit) {\n      total\n      hasMore\n      items {\n        ...InvoiceFields\n      }\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  query BillingProfile {\n    billingProfile {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n"): (typeof documents)["\n  query BillingProfile {\n    billingProfile {\n      legalName\n      email\n      phone\n      city\n      state\n      postalCode\n      country\n      gstin\n      updatedAt\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  fragment ChatEventFields on ChatEvent {\n    __typename\n    ... on MessageStartEvent {\n      conversationId\n      userMessageId\n      assistantMessageId\n      model\n    }\n    ... on SourcesEvent {\n      sources {\n        index\n        documentId\n        fileName\n        pageStart\n        pageEnd\n        snippet\n      }\n    }\n    ... on DeltaEvent {\n      text\n    }\n    ... on DoneEvent {\n      assistantMessageId\n      status\n      finishReason\n      durationMs\n      usage {\n        inputTokens\n        outputTokens\n      }\n    }\n    ... on ErrorEvent {\n      code\n      message\n      assistantMessageId\n    }\n    ... on TitleEvent {\n      conversationId\n      title\n    }\n  }\n"): (typeof documents)["\n  fragment ChatEventFields on ChatEvent {\n    __typename\n    ... on MessageStartEvent {\n      conversationId\n      userMessageId\n      assistantMessageId\n      model\n    }\n    ... on SourcesEvent {\n      sources {\n        index\n        documentId\n        fileName\n        pageStart\n        pageEnd\n        snippet\n      }\n    }\n    ... on DeltaEvent {\n      text\n    }\n    ... on DoneEvent {\n      assistantMessageId\n      status\n      finishReason\n      durationMs\n      usage {\n        inputTokens\n        outputTokens\n      }\n    }\n    ... on ErrorEvent {\n      code\n      message\n      assistantMessageId\n    }\n    ... on TitleEvent {\n      conversationId\n      title\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  subscription SendMessage($conversationId: UUID!, $input: SendMessageInput!) {\n    sendMessage(conversationId: $conversationId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n"): (typeof documents)["\n  subscription SendMessage($conversationId: UUID!, $input: SendMessageInput!) {\n    sendMessage(conversationId: $conversationId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  subscription EditMessage($conversationId: UUID!, $messageId: UUID!, $input: EditMessageInput!) {\n    editMessage(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n"): (typeof documents)["\n  subscription EditMessage($conversationId: UUID!, $messageId: UUID!, $input: EditMessageInput!) {\n    editMessage(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  subscription RegenerateReply($conversationId: UUID!, $messageId: UUID!, $input: RegenerateInput) {\n    regenerateReply(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n"): (typeof documents)["\n  subscription RegenerateReply($conversationId: UUID!, $messageId: UUID!, $input: RegenerateInput) {\n    regenerateReply(conversationId: $conversationId, messageId: $messageId, input: $input) {\n      ...ChatEventFields\n    }\n  }\n  \n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  subscription DocumentProgress($documentId: UUID!) {\n    documentProgress(documentId: $documentId) {\n      id\n      status\n      stage\n      progress\n      errorMessage\n      chunkCount\n      updatedAt\n    }\n  }\n"): (typeof documents)["\n  subscription DocumentProgress($documentId: UUID!) {\n    documentProgress(documentId: $documentId) {\n      id\n      status\n      stage\n      progress\n      errorMessage\n      chunkCount\n      updatedAt\n    }\n  }\n"];
/**
 * The graphql function is used to parse GraphQL queries into a document that can be used by GraphQL clients.
 */
export function graphql(source: "\n  subscription NotificationReceived($since: DateTime) {\n    notificationReceived(since: $since) {\n      id\n      type\n      title\n      body\n      readAt\n      createdAt\n    }\n  }\n"): (typeof documents)["\n  subscription NotificationReceived($since: DateTime) {\n    notificationReceived(since: $since) {\n      id\n      type\n      title\n      body\n      readAt\n      createdAt\n    }\n  }\n"];

export function graphql(source: string) {
  return (documents as any)[source] ?? {};
}

export type DocumentType<TDocumentNode extends DocumentNode<any, any>> = TDocumentNode extends DocumentNode<  infer TType,  any>  ? TType  : never;