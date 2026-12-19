import { apiClient, PaginatedResponse } from './client';
import type {
  User,
  Tenant,
  Contact,
  ContactFilters,
  Chat,
  ChatFilters,
  Message,
  MessageFilters,
  MediaItem,
  MediaFilters,
  IngestionConnector,
  IngestionFilters,
  IngestionJob,
  JobFilters,
  SearchResult,
  AnalyticsData,
  SavedSearch,
  ApiKey,
  Webhook,
  AuditLog,
  SystemHealth,
  LoginForm,
  RegisterForm,
  ForgotPasswordForm,
  ResetPasswordForm,
  ContactForm,
  ChatForm,
  MessageForm,
  ConnectorForm,
  WebhookForm,
  ApiKeyForm,
  UserForm,
  RoleForm,
  TenantForm,
  PaginationParams,
  MessageType,
  MessageDirection,
  MessageStatus,
} from '@/types';

// Auth endpoints
export const authApi = {
  login: (data: LoginForm) => apiClient.post<{ user: User; accessToken: string; refreshToken: string }>('/auth/login', data),
  register: (data: RegisterForm) => apiClient.post<{ user: User; accessToken: string; refreshToken: string }>('/auth/register', data),
  logout: () => apiClient.post('/auth/logout'),
  refresh: () => apiClient.post<{ accessToken: string }>('/auth/refresh'),
  me: () => apiClient.get<User>('/auth/me'),
  forgotPassword: (data: ForgotPasswordForm) => apiClient.post('/auth/forgot-password', data),
  resetPassword: (data: ResetPasswordForm) => apiClient.post('/auth/reset-password', data),
  verifyEmail: (token: string) => apiClient.post('/auth/verify-email', { token }),
  resendVerification: () => apiClient.post('/auth/resend-verification'),
};

// User endpoints
export const userApi = {
  list: (params?: PaginationParams) => apiClient.get<PaginatedResponse<User>>('/users', { params }),
  get: (id: string) => apiClient.get<User>(`/users/${id}`),
  create: (data: UserForm) => apiClient.post<User>('/users', data),
  update: (id: string, data: Partial<UserForm>) => apiClient.patch<User>(`/users/${id}`, data),
  delete: (id: string) => apiClient.delete(`/users/${id}`),
  updateProfile: (data: Partial<UserForm>) => apiClient.patch<User>('/users/me', data),
  changePassword: (data: { currentPassword: string; newPassword: string }) =>
    apiClient.post('/users/me/password', data),
  updatePreferences: (data: Partial<User['preferences']>) => apiClient.patch<User['preferences']>('/users/me/preferences', data),
};

// Tenant endpoints
export const tenantApi = {
  get: () => apiClient.get<Tenant>('/tenant'),
  update: (data: Partial<TenantForm>) => apiClient.patch<Tenant>('/tenant', data),
  getSettings: () => apiClient.get<Tenant['settings']>('/tenant/settings'),
  updateSettings: (data: Partial<Tenant['settings']>) => apiClient.patch<Tenant['settings']>('/tenant/settings', data),
  getLimits: () => apiClient.get<Tenant['limits']>('/tenant/limits'),
  updateLimits: (data: Partial<Tenant['limits']>) => apiClient.patch<Tenant['limits']>('/tenant/limits', data),
};

// Contact endpoints
export const contactApi = {
  list: (filters?: ContactFilters) => apiClient.get<PaginatedResponse<Contact>>('/contacts', { params: filters }),
  get: (id: string) => apiClient.get<Contact>(`/contacts/${id}`),
  create: (data: ContactForm) => apiClient.post<Contact>('/contacts', data),
  update: (id: string, data: Partial<ContactForm>) => apiClient.patch<Contact>(`/contacts/${id}`, data),
  delete: (id: string) => apiClient.delete(`/contacts/${id}`),
  bulkDelete: (ids: string[]) => apiClient.delete('/contacts/bulk', { data: { ids } }),
  bulkUpdate: (ids: string[], data: Partial<ContactForm>) => apiClient.patch('/contacts/bulk', { ids, data }),
  export: (filters?: ContactFilters) => apiClient.download('/contacts/export', 'contacts.csv'),
  import: (file: File) => apiClient.upload<{ imported: number; failed: number; errors: unknown[] }>('/contacts/import', file),
  getTags: () => apiClient.get<string[]>('/contacts/tags'),
  addTag: (id: string, tag: string) => apiClient.post(`/contacts/${id}/tags`, { tag }),
  removeTag: (id: string, tag: string) => apiClient.delete(`/contacts/${id}/tags/${tag}`),
  merge: (primaryId: string, secondaryIds: string[]) => apiClient.post('/contacts/merge', { primaryId, secondaryIds }),
};

// Chat endpoints
export const chatApi = {
  list: (filters?: ChatFilters) => apiClient.get<PaginatedResponse<Chat>>('/chats', { params: filters }),
  get: (id: string) => apiClient.get<Chat>(`/chats/${id}`),
  create: (data: ChatForm) => apiClient.post<Chat>('/chats', data),
  update: (id: string, data: Partial<ChatForm>) => apiClient.patch<Chat>(`/chats/${id}`, data),
  delete: (id: string) => apiClient.delete(`/chats/${id}`),
  archive: (id: string) => apiClient.post(`/chats/${id}/archive`),
  unarchive: (id: string) => apiClient.post(`/chats/${id}/unarchive`),
  pin: (id: string) => apiClient.post(`/chats/${id}/pin`),
  unpin: (id: string) => apiClient.post(`/chats/${id}/unpin`),
  mute: (id: string, duration?: number) => apiClient.post(`/chats/${id}/mute`, { duration }),
  unmute: (id: string) => apiClient.post(`/chats/${id}/unmute`),
  markAsRead: (id: string) => apiClient.post(`/chats/${id}/read`),
  markAsUnread: (id: string) => apiClient.post(`/chats/${id}/unread`),
  getParticipants: (id: string) => apiClient.get<Chat['participants']>(`/chats/${id}/participants`),
  addParticipant: (id: string, contactId: string) => apiClient.post(`/chats/${id}/participants`, { contactId }),
  removeParticipant: (id: string, contactId: string) => apiClient.delete(`/chats/${id}/participants/${contactId}`),
};

// Message endpoints
export const messageApi = {
  list: (filters?: MessageFilters) => apiClient.get<PaginatedResponse<Message>>('/messages', { params: filters }),
  get: (id: string) => apiClient.get<Message>(`/messages/${id}`),
  create: (data: MessageForm) => apiClient.post<Message>('/messages', data),
  update: (id: string, data: { content: Message['content'] }) => apiClient.patch<Message>(`/messages/${id}`, data),
  delete: (id: string) => apiClient.delete(`/messages/${id}`),
  send: (chatId: string, data: Omit<MessageForm, 'chatId'>) => apiClient.post<Message>(`/chats/${chatId}/messages`, data),
  forward: (messageId: string, chatIds: string[]) => apiClient.post('/messages/forward', { messageId, chatIds }),
  react: (messageId: string, emoji: string) => apiClient.post(`/messages/${messageId}/reactions`, { emoji }),
  removeReaction: (messageId: string, emoji: string) => apiClient.delete(`/messages/${messageId}/reactions/${emoji}`),
  getReactions: (messageId: string) => apiClient.get<Message['reactions']>(`/messages/${messageId}/reactions`),
  search: (query: string, filters?: MessageFilters) => apiClient.get<SearchResult<Message>>('/messages/search', { params: { q: query, ...filters } }),
  getConversation: (chatId: string, before?: string, limit?: number) =>
    apiClient.get<Message[]>(`/chats/${chatId}/messages`, { params: { before, limit } }),
  markAsRead: (messageId: string) => apiClient.post(`/messages/${messageId}/read`),
  getStatus: (messageId: string) => apiClient.get<{ status: MessageStatus }>(`/messages/${messageId}/status`),
};

// Media endpoints
export const mediaApi = {
  list: (filters?: MediaFilters) => apiClient.get<PaginatedResponse<MediaItem>>('/media', { params: filters }),
  get: (id: string) => apiClient.get<MediaItem>(`/media/${id}`),
  upload: (file: File, chatId?: string, contactId?: string) =>
    apiClient.upload<MediaItem>('/media', file, undefined, { chatId, contactId }),
  download: (id: string, filename?: string) => apiClient.download(`/media/${id}/download`, filename),
  getPresignedUrl: (id: string, expiry?: number) => apiClient.get<{ url: string; expiresAt: string }>(`/media/${id}/presigned-url`, { params: { expiry } }),
  delete: (id: string) => apiClient.delete(`/media/${id}`),
  bulkDelete: (ids: string[]) => apiClient.delete('/media/bulk', { data: { ids } }),
  getMetadata: (id: string) => apiClient.get<MediaItem['metadata']>(`/media/${id}/metadata`),
  updateMetadata: (id: string, metadata: Record<string, unknown>) => apiClient.patch(`/media/${id}/metadata`, { metadata }),
};

// Ingestion endpoints
export const ingestionApi = {
  // Connectors
  listConnectors: (filters?: IngestionFilters) => apiClient.get<PaginatedResponse<IngestionConnector>>('/ingestion/connectors', { params: filters }),
  getConnector: (id: string) => apiClient.get<IngestionConnector>(`/ingestion/connectors/${id}`),
  createConnector: (data: ConnectorForm) => apiClient.post<IngestionConnector>('/ingestion/connectors', data),
  updateConnector: (id: string, data: Partial<ConnectorForm>) => apiClient.patch<IngestionConnector>(`/ingestion/connectors/${id}`, data),
  deleteConnector: (id: string) => apiClient.delete(`/ingestion/connectors/${id}`),
  testConnector: (id: string) => apiClient.post<{ success: boolean; details?: unknown }>(`/ingestion/connectors/${id}/test`),
  enableConnector: (id: string) => apiClient.post(`/ingestion/connectors/${id}/enable`),
  disableConnector: (id: string) => apiClient.post(`/ingestion/connectors/${id}/disable`),

  // Jobs
  listJobs: (filters?: JobFilters) => apiClient.get<PaginatedResponse<IngestionJob>>('/ingestion/jobs', { params: filters }),
  getJob: (id: string) => apiClient.get<IngestionJob>(`/ingestion/jobs/${id}`),
  triggerJob: (connectorId: string, type?: IngestionJob['type']) => apiClient.post<IngestionJob>('/ingestion/jobs', { connectorId, type: type || 'manual' }),
  cancelJob: (id: string) => apiClient.post(`/ingestion/jobs/${id}/cancel`),
  retryJob: (id: string) => apiClient.post(`/ingestion/jobs/${id}/retry`),
  getJobLogs: (id: string) => apiClient.get<string[]>(`/ingestion/jobs/${id}/logs`),

  // Stats
  getStats: (connectorId?: string) => apiClient.get<{ connectors: IngestionConnector['stats'][]; total: IngestionConnector['stats'] }>('/ingestion/stats', { params: { connectorId } }),
};

// Search endpoints
export const searchApi = {
  search: (query: string, filters?: Record<string, unknown>) =>
    apiClient.get<SearchResult<unknown>>('/search', { params: { q: query, ...filters } }),
  getSuggestions: (query: string) => apiClient.get<string[]>('/search/suggestions', { params: { q: query } }),
  getFacets: (query: string) => apiClient.get<SearchResult<unknown>['facets']>('/search/facets', { params: { q: query } }),
  saveSearch: (data: { name: string; query: string; filters: Record<string, unknown> }) => apiClient.post<SavedSearch>('/search/saved', data),
  listSavedSearches: () => apiClient.get<SavedSearch[]>('/search/saved'),
  getSavedSearch: (id: string) => apiClient.get<SavedSearch>(`/search/saved/${id}`),
  updateSavedSearch: (id: string, data: Partial<SavedSearch>) => apiClient.patch<SavedSearch>(`/search/saved/${id}`, data),
  deleteSavedSearch: (id: string) => apiClient.delete(`/search/saved/${id}`),
};

// Analytics endpoints
export const analyticsApi = {
  getOverview: (params?: { dateFrom?: string; dateTo?: string; interval?: string }) =>
    apiClient.get<AnalyticsData>('/analytics/overview', { params }),
  getMessageVolume: (params?: { dateFrom?: string; dateTo?: string; interval?: string }) =>
    apiClient.get<AnalyticsData['messageVolume']>('/analytics/message-volume', { params }),
  getContactGrowth: (params?: { dateFrom?: string; dateTo?: string; interval?: string }) =>
    apiClient.get<AnalyticsData['contactGrowth']>('/analytics/contact-growth', { params }),
  getChatActivity: (params?: { dateFrom?: string; dateTo?: string; interval?: string }) =>
    apiClient.get<AnalyticsData['chatActivity']>('/analytics/chat-activity', { params }),
  getMediaTypes: (params?: { dateFrom?: string; dateTo?: string }) =>
    apiClient.get<AnalyticsData['mediaTypes']>('/analytics/media-types', { params }),
  getIngestionPerformance: (params?: { dateFrom?: string; dateTo?: string; interval?: string }) =>
    apiClient.get<AnalyticsData['ingestionPerformance']>('/analytics/ingestion-performance', { params }),
  getTopContacts: (params?: { limit?: number; dateFrom?: string; dateTo?: string }) =>
    apiClient.get<AnalyticsData['topContacts']>('/analytics/top-contacts', { params }),
  getTopChats: (params?: { limit?: number; dateFrom?: string; dateTo?: string }) =>
    apiClient.get<AnalyticsData['topChats']>('/analytics/top-chats', { params }),
  getResponseTimes: (params?: { dateFrom?: string; dateTo?: string; interval?: string }) =>
    apiClient.get<AnalyticsData['responseTimes']>('/analytics/response-times', { params }),
  getMessageTypes: (params?: { dateFrom?: string; dateTo?: string }) =>
    apiClient.get<AnalyticsData['messageTypes']>('/analytics/message-types', { params }),
  getDirections: (params?: { dateFrom?: string; dateTo?: string }) =>
    apiClient.get<AnalyticsData['directions']>('/analytics/directions', { params }),
  getStatuses: (params?: { dateFrom?: string; dateTo?: string }) =>
    apiClient.get<AnalyticsData['statuses']>('/analytics/statuses', { params }),
  exportReport: (type: string, params?: Record<string, unknown>) =>
    apiClient.download(`/analytics/export/${type}`, `analytics-${type}.csv`),
};

// API Key endpoints
export const apiKeyApi = {
  list: () => apiClient.get<ApiKey[]>('/api-keys'),
  get: (id: string) => apiClient.get<ApiKey>(`/api-keys/${id}`),
  create: (data: ApiKeyForm) => apiClient.post<ApiKey & { key: string }>('/api-keys', data),
  update: (id: string, data: Partial<ApiKeyForm>) => apiClient.patch<ApiKey>(`/api-keys/${id}`, data),
  delete: (id: string) => apiClient.delete(`/api-keys/${id}`),
  revoke: (id: string) => apiClient.post(`/api-keys/${id}/revoke`),
  regenerate: (id: string) => apiClient.post<{ key: string }>(`/api-keys/${id}/regenerate`),
};

// Webhook endpoints
export const webhookApi = {
  list: () => apiClient.get<Webhook[]>('/webhooks'),
  get: (id: string) => apiClient.get<Webhook>(`/webhooks/${id}`),
  create: (data: WebhookForm) => apiClient.post<Webhook>('/webhooks', data),
  update: (id: string, data: Partial<WebhookForm>) => apiClient.patch<Webhook>(`/webhooks/${id}`, data),
  delete: (id: string) => apiClient.delete(`/webhooks/${id}`),
  test: (id: string) => apiClient.post<{ success: boolean; response?: unknown }>(`/webhooks/${id}/test`),
  getDeliveries: (id: string, params?: PaginationParams) => apiClient.get<PaginatedResponse<{ id: string; status: number; timestamp: string; response?: unknown }>>(`/webhooks/${id}/deliveries`, { params }),
  retryDelivery: (id: string, deliveryId: string) => apiClient.post(`/webhooks/${id}/deliveries/${deliveryId}/retry`),
};

// Admin endpoints (superadmin only)
export const adminApi = {
  // Tenants
  listTenants: (params?: PaginationParams) => apiClient.get<PaginatedResponse<Tenant>>('/admin/tenants', { params }),
  getTenant: (id: string) => apiClient.get<Tenant>(`/admin/tenants/${id}`),
  createTenant: (data: TenantForm) => apiClient.post<Tenant>('/admin/tenants', data),
  updateTenant: (id: string, data: Partial<TenantForm>) => apiClient.patch<Tenant>(`/admin/tenants/${id}`, data),
  deleteTenant: (id: string) => apiClient.delete(`/admin/tenants/${id}`),
  suspendTenant: (id: string) => apiClient.post(`/admin/tenants/${id}/suspend`),
  activateTenant: (id: string) => apiClient.post(`/admin/tenants/${id}/activate`),

  // System health
  getSystemHealth: () => apiClient.get<SystemHealth>('/admin/system-health'),
  getMetrics: () => apiClient.get<SystemHealth['metrics']>('/admin/metrics'),

  // Audit logs
  listAuditLogs: (params?: PaginationParams & { userId?: string; action?: string; resource?: string; dateFrom?: string; dateTo?: string }) =>
    apiClient.get<PaginatedResponse<AuditLog>>('/admin/audit-logs', { params }),
  getAuditLog: (id: string) => apiClient.get<AuditLog>(`/admin/audit-logs/${id}`),

  // Users
  listAllUsers: (params?: PaginationParams) => apiClient.get<PaginatedResponse<User>>('/admin/users', { params }),
  impersonateUser: (userId: string) => apiClient.post<{ accessToken: string }>(`/admin/users/${userId}/impersonate`),
};

// Role endpoints
export const roleApi = {
  list: () => apiClient.get<RoleForm[]>('/roles'),
  get: (id: string) => apiClient.get<RoleForm>(`/roles/${id}`),
  create: (data: RoleForm) => apiClient.post<RoleForm>('/roles', data),
  update: (id: string, data: Partial<RoleForm>) => apiClient.patch<RoleForm>(`/roles/${id}`, data),
  delete: (id: string) => apiClient.delete(`/roles/${id}`),
  getPermissions: () => apiClient.get<string[]>('/roles/permissions'),
};