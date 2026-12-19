// Core types for the WhatsApp Automation Platform

export interface User {
  id: string;
  email: string;
  name: string;
  avatar?: string;
  role: UserRole;
  tenantId: string;
  createdAt: string;
  updatedAt: string;
  lastLoginAt?: string;
  isActive: boolean;
  preferences: UserPreferences;
}

export type UserRole = 'superadmin' | 'admin' | 'manager' | 'analyst' | 'viewer';

export interface UserPreferences {
  theme: 'light' | 'dark' | 'system';
  language: string;
  timezone: string;
  notifications: NotificationPreferences;
  dashboard: DashboardPreferences;
}

export interface NotificationPreferences {
  email: boolean;
  push: boolean;
  inApp: boolean;
  ingestionComplete: boolean;
  ingestionFailed: boolean;
  newMessages: boolean;
  mentions: boolean;
}

export interface DashboardPreferences {
  defaultView: 'overview' | 'contacts' | 'chats' | 'messages';
  itemsPerPage: number;
  compactMode: boolean;
  autoRefresh: boolean;
  refreshInterval: number;
}

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  logo?: string;
  domain?: string;
  settings: TenantSettings;
  limits: TenantLimits;
  createdAt: string;
  updatedAt: string;
  isActive: boolean;
}

export interface TenantSettings {
  branding: BrandingSettings;
  features: FeatureFlags;
  integrations: IntegrationSettings;
  retention: RetentionSettings;
}

export interface BrandingSettings {
  primaryColor: string;
  logo?: string;
  favicon?: string;
  customCss?: string;
}

export interface FeatureFlags {
  ingestion: boolean;
  analytics: boolean;
  search: boolean;
  media: boolean;
  webhooks: boolean;
  apiAccess: boolean;
}

export interface IntegrationSettings {
  whatsapp: WhatsAppIntegrationSettings;
  webhooks: WebhookIntegrationSettings;
}

export interface WhatsAppIntegrationSettings {
  phoneNumberId: string;
  businessAccountId: string;
  webhookUrl: string;
  verifyToken: string;
}

export interface WebhookIntegrationSettings {
  url: string;
  secret: string;
  events: string[];
}

export interface RetentionSettings {
  messagesDays: number;
  mediaDays: number;
  logsDays: number;
}

export interface TenantLimits {
  maxContacts: number;
  maxChats: number;
  maxMessagesPerMonth: number;
  maxMediaStorageGB: number;
  maxApiCallsPerDay: number;
  maxUsers: number;
}

export interface Contact {
  id: string;
  tenantId: string;
  phoneNumber: string;
  name?: string;
  avatar?: string;
  profile: ContactProfile;
  tags: string[];
  customFields: Record<string, unknown>;
  source: ContactSource;
  status: ContactStatus;
  optInStatus: OptInStatus;
  lastMessageAt?: string;
  createdAt: string;
  updatedAt: string;
  _count?: {
    chats: number;
    messages: number;
  };
}

export interface ContactProfile {
  firstName?: string;
  lastName?: string;
  company?: string;
  title?: string;
  email?: string;
  address?: string;
  city?: string;
  country?: string;
  timezone?: string;
  locale?: string;
  birthday?: string;
  notes?: string;
}

export type ContactSource = 'whatsapp' | 'import' | 'api' | 'manual' | 'webhook';
export type ContactStatus = 'active' | 'inactive' | 'blocked' | 'opted_out';
export type OptInStatus = 'opted_in' | 'opted_out' | 'pending' | 'unknown';

export interface Chat {
  id: string;
  tenantId: string;
  contactId: string;
  contact?: Contact;
  type: ChatType;
  name?: string;
  avatar?: string;
  participants: ChatParticipant[];
  lastMessage?: Message;
  lastMessageAt?: string;
  unreadCount: number;
  isArchived: boolean;
  isPinned: boolean;
  isMuted: boolean;
  muteUntil?: string;
  metadata: Record<string, unknown>;
  createdAt: string;
  updatedAt: string;
}

export type ChatType = 'individual' | 'group' | 'broadcast';

export interface ChatParticipant {
  contactId: string;
  contact?: Contact;
  role: ParticipantRole;
  joinedAt: string;
  leftAt?: string;
}

export type ParticipantRole = 'admin' | 'member';

export interface Message {
  id: string;
  tenantId: string;
  chatId: string;
  chat?: Chat;
  contactId: string;
  contact?: Contact;
  type: MessageType;
  direction: MessageDirection;
  status: MessageStatus;
  content: MessageContent;
  media?: MediaItem;
  quotedMessageId?: string;
  quotedMessage?: Message;
  reactions: MessageReaction[];
  isEdited: boolean;
  editedAt?: string;
  isDeleted: boolean;
  deletedAt?: string;
  metadata: Record<string, unknown>;
  createdAt: string;
  updatedAt: string;
}

export type MessageType =
  | 'text'
  | 'image'
  | 'video'
  | 'audio'
  | 'document'
  | 'sticker'
  | 'location'
  | 'contact'
  | 'contact_list'
  | 'interactive'
  | 'template'
  | 'system'
  | 'unsupported';

export type MessageDirection = 'inbound' | 'outbound';
export type MessageStatus = 'pending' | 'sent' | 'delivered' | 'read' | 'failed' | 'deleted';

export interface MessageContent {
  text?: string;
  caption?: string;
  formattedText?: FormattedText[];
  interactive?: InteractiveContent;
  template?: TemplateContent;
  location?: LocationContent;
  contact?: ContactContent;
  contacts?: ContactContent[];
}

export interface FormattedText {
  type: 'text' | 'bold' | 'italic' | 'strikethrough' | 'monospace' | 'link';
  text: string;
  url?: string;
}

export interface InteractiveContent {
  type: 'button' | 'list' | 'product' | 'flow';
  header?: InteractiveHeader;
  body: string;
  footer?: string;
  action: InteractiveAction;
}

export interface InteractiveHeader {
  type: 'text' | 'image' | 'video' | 'document';
  text?: string;
  mediaId?: string;
}

export interface InteractiveAction {
  type: 'button' | 'list' | 'catalog' | 'flow';
  buttons?: InteractiveButton[];
  sections?: InteractiveSection[];
  catalogId?: string;
  flowId?: string;
  flowAction?: string;
  flowMode?: string;
}

export interface InteractiveButton {
  type: 'reply' | 'url' | 'call' | 'copy' | 'flow';
  title: string;
  id?: string;
  url?: string;
  phoneNumber?: string;
  copyCode?: string;
  flowId?: string;
  flowAction?: string;
}

export interface InteractiveSection {
  title: string;
  rows: InteractiveRow[];
}

export interface InteractiveRow {
  id: string;
  title: string;
  description?: string;
}

export interface TemplateContent {
  name: string;
  language: string;
  namespace?: string;
  components: TemplateComponent[];
}

export interface TemplateComponent {
  type: 'header' | 'body' | 'footer' | 'button';
  parameters: TemplateParameter[];
}

export interface TemplateParameter {
  type: 'text' | 'currency' | 'date_time' | 'image' | 'document' | 'video';
  text?: string;
  currency?: CurrencyParameter;
  dateTime?: DateTimeParameter;
  mediaId?: string;
}

export interface CurrencyParameter {
  fallbackValue: string;
  code: string;
  amount: number;
}

export interface DateTimeParameter {
  fallbackValue: string;
}

export interface LocationContent {
  latitude: number;
  longitude: number;
  name?: string;
  address?: string;
}

export interface ContactContent {
  name: ContactName;
  phones?: ContactPhone[];
  emails?: ContactEmail[];
  urls?: ContactUrl[];
  addresses?: ContactAddress[];
  birthday?: string;
  org?: ContactOrg;
}

export interface ContactName {
  formattedName?: string;
  firstName?: string;
  lastName?: string;
  middleName?: string;
  suffix?: string;
  prefix?: string;
}

export interface ContactPhone {
  phone: string;
  type?: string;
  waId?: string;
}

export interface ContactEmail {
  email: string;
  type?: string;
}

export interface ContactUrl {
  url: string;
  type?: string;
}

export interface ContactAddress {
  street?: string;
  city?: string;
  state?: string;
  zip?: string;
  country?: string;
  countryCode?: string;
  type?: string;
}

export interface ContactOrg {
  company?: string;
  department?: string;
  title?: string;
}

export interface MessageReaction {
  id: string;
  messageId: string;
  contactId: string;
  contact?: Contact;
  emoji: string;
  createdAt: string;
}

export interface MediaItem {
  id: string;
  tenantId: string;
  messageId?: string;
  chatId?: string;
  contactId?: string;
  type: MediaType;
  mimeType: string;
  fileName?: string;
  fileSize: number;
  width?: number;
  height?: number;
  duration?: number;
  url: string;
  thumbnailUrl?: string;
  sha256: string;
  metadata: Record<string, unknown>;
  createdAt: string;
  updatedAt: string;
}

export type MediaType = 'image' | 'video' | 'audio' | 'document' | 'sticker';

export interface IngestionConnector {
  id: string;
  tenantId: string;
  name: string;
  type: ConnectorType;
  status: ConnectorStatus;
  config: ConnectorConfig;
  schedule?: IngestionSchedule;
  lastRunAt?: string;
  lastRunStatus?: ConnectorRunStatus;
  lastRunError?: string;
  nextRunAt?: string;
  stats: ConnectorStats;
  createdAt: string;
  updatedAt: string;
}

export type ConnectorType = 'whatsapp_web' | 'whatsapp_business' | 'whatsapp_cloud' | 'twilio' | 'signal' | 'telegram';
export type ConnectorStatus = 'active' | 'inactive' | 'error' | 'pending_setup';
export type ConnectorRunStatus = 'success' | 'failed' | 'running' | 'partial';

export interface ConnectorConfig {
  phoneNumber?: string;
  accountSid?: string;
  authToken?: string;
  apiKey?: string;
  apiSecret?: string;
  webhookUrl?: string;
  verifyToken?: string;
  businessAccountId?: string;
  phoneNumberId?: string;
  sessionPath?: string;
  proxyUrl?: string;
  customHeaders?: Record<string, string>;
}

export interface IngestionSchedule {
  enabled: boolean;
  cron: string;
  timezone: string;
  catchUp: boolean;
}

export interface ConnectorStats {
  totalRuns: number;
  successfulRuns: number;
  failedRuns: number;
  totalMessagesIngested: number;
  totalMediaIngested: number;
  lastRunDurationMs?: number;
  averageRunDurationMs?: number;
}

export interface IngestionJob {
  id: string;
  tenantId: string;
  connectorId: string;
  connector?: IngestionConnector;
  status: JobStatus;
  type: JobType;
  progress: JobProgress;
  startedAt: string;
  completedAt?: string;
  error?: string;
  stats: JobStats;
  createdAt: string;
  updatedAt: string;
}

export type JobStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
export type JobType = 'full_sync' | 'incremental_sync' | 'media_sync' | 'contact_sync' | 'manual';

export interface JobProgress {
  current: number;
  total: number;
  percentage: number;
  currentStep: string;
  steps: JobStep[];
}

export interface JobStep {
  name: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'skipped';
  startedAt?: string;
  completedAt?: string;
  error?: string;
  itemsProcessed: number;
  itemsTotal: number;
}

export interface JobStats {
  messagesProcessed: number;
  messagesCreated: number;
  messagesUpdated: number;
  messagesFailed: number;
  mediaProcessed: number;
  mediaCreated: number;
  mediaFailed: number;
  contactsProcessed: number;
  contactsCreated: number;
  contactsUpdated: number;
  contactsFailed: number;
  durationMs: number;
}

export interface SearchResult<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
  facets: SearchFacet[];
  took: number;
}

export interface SearchFacet {
  field: string;
  label: string;
  type: 'terms' | 'range' | 'date';
  values: SearchFacetValue[];
}

export interface SearchFacetValue {
  value: string;
  count: number;
  selected: boolean;
}

export interface SavedSearch {
  id: string;
  tenantId: string;
  userId: string;
  name: string;
  query: string;
  filters: Record<string, unknown>;
  facetFilters: Record<string, string[]>;
  isDefault: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface AnalyticsData {
  messageVolume: TimeSeriesData[];
  contactGrowth: TimeSeriesData[];
  chatActivity: TimeSeriesData[];
  mediaTypes: CategoryData[];
  ingestionPerformance: TimeSeriesData[];
  topContacts: ContactStat[];
  topChats: ChatStat[];
  responseTimes: TimeSeriesData[];
  messageTypes: CategoryData[];
  directions: CategoryData[];
  statuses: CategoryData[];
}

export interface TimeSeriesData {
  date: string;
  value: number;
  label?: string;
}

export interface CategoryData {
  category: string;
  value: number;
  percentage: number;
}

export interface ContactStat {
  contactId: string;
  contactName: string;
  contactPhone: string;
  messageCount: number;
  lastMessageAt: string;
}

export interface ChatStat {
  chatId: string;
  chatName: string;
  messageCount: number;
  participantCount: number;
  lastMessageAt: string;
}

export interface ApiKey {
  id: string;
  tenantId: string;
  userId: string;
  name: string;
  key: string;
  prefix: string;
  hashedKey: string;
  permissions: ApiKeyPermission[];
  expiresAt?: string;
  lastUsedAt?: string;
  createdAt: string;
  updatedAt: string;
}

export type ApiKeyPermission =
  | 'contacts:read'
  | 'contacts:write'
  | 'chats:read'
  | 'chats:write'
  | 'messages:read'
  | 'messages:write'
  | 'media:read'
  | 'media:write'
  | 'ingestion:read'
  | 'ingestion:write'
  | 'search:read'
  | 'analytics:read'
  | 'webhooks:read'
  | 'webhooks:write'
  | 'admin:read'
  | 'admin:write';

export interface Webhook {
  id: string;
  tenantId: string;
  name: string;
  url: string;
  secret: string;
  events: WebhookEvent[];
  isActive: boolean;
  retryPolicy: WebhookRetryPolicy;
  headers: Record<string, string>;
  lastTriggeredAt?: string;
  lastStatus?: number;
  failureCount: number;
  createdAt: string;
  updatedAt: string;
}

export type WebhookEvent =
  | 'message.created'
  | 'message.updated'
  | 'message.deleted'
  | 'contact.created'
  | 'contact.updated'
  | 'contact.deleted'
  | 'chat.created'
  | 'chat.updated'
  | 'chat.archived'
  | 'media.created'
  | 'media.deleted'
  | 'ingestion.started'
  | 'ingestion.completed'
  | 'ingestion.failed';

export interface WebhookRetryPolicy {
  maxRetries: number;
  initialDelayMs: number;
  maxDelayMs: number;
  backoffMultiplier: number;
}

export interface AuditLog {
  id: string;
  tenantId: string;
  userId?: string;
  userName?: string;
  action: string;
  resource: string;
  resourceId?: string;
  oldValues?: Record<string, unknown>;
  newValues?: Record<string, unknown>;
  ipAddress?: string;
  userAgent?: string;
  metadata?: Record<string, unknown>;
  createdAt: string;
}

export interface SystemHealth {
  status: 'healthy' | 'degraded' | 'unhealthy';
  services: ServiceHealth[];
  metrics: SystemMetrics;
  checkedAt: string;
}

export interface ServiceHealth {
  name: string;
  status: 'healthy' | 'degraded' | 'unhealthy';
  latencyMs?: number;
  error?: string;
  lastChecked: string;
}

export interface SystemMetrics {
  cpuUsage: number;
  memoryUsage: number;
  diskUsage: number;
  activeConnections: number;
  requestsPerSecond: number;
  averageResponseTimeMs: number;
  errorRate: number;
}

// Pagination
export interface PaginationParams {
  page: number;
  pageSize: number;
  sortBy?: string;
  sortOrder?: 'asc' | 'desc';
}

export interface PaginatedResponse<T> {
  data: T[];
  meta: {
    total: number;
    page: number;
    pageSize: number;
    totalPages: number;
  };
}

// Filters
export interface ContactFilters extends PaginationParams {
  search?: string;
  status?: ContactStatus[];
  optInStatus?: OptInStatus[];
  tags?: string[];
  source?: ContactSource[];
  dateFrom?: string;
  dateTo?: string;
  hasChats?: boolean;
}

export interface ChatFilters extends PaginationParams {
  search?: string;
  type?: ChatType[];
  isArchived?: boolean;
  isPinned?: boolean;
  isMuted?: boolean;
  contactId?: string;
  dateFrom?: string;
  dateTo?: string;
  hasUnread?: boolean;
}

export interface MessageFilters extends PaginationParams {
  search?: string;
  type?: MessageType[];
  direction?: MessageDirection[];
  status?: MessageStatus[];
  chatId?: string;
  contactId?: string;
  dateFrom?: string;
  dateTo?: string;
  hasMedia?: boolean;
  isEdited?: boolean;
  isDeleted?: boolean;
}

export interface MediaFilters extends PaginationParams {
  search?: string;
  type?: MediaType[];
  mimeType?: string;
  chatId?: string;
  contactId?: string;
  dateFrom?: string;
  dateTo?: string;
  minSize?: number;
  maxSize?: number;
}

export interface IngestionFilters extends PaginationParams {
  search?: string;
  type?: ConnectorType[];
  status?: ConnectorStatus[];
  dateFrom?: string;
  dateTo?: string;
}

export interface JobFilters extends PaginationParams {
  search?: string;
  connectorId?: string;
  status?: JobStatus[];
  type?: JobType[];
  dateFrom?: string;
  dateTo?: string;
}

// API Response types
export interface ApiResponse<T> {
  data: T;
  meta?: Record<string, unknown>;
}

export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  statusCode: number;
}

export interface ValidationError {
  field: string;
  message: string;
  code: string;
}

// Form types
export interface LoginForm {
  email: string;
  password: string;
  rememberMe: boolean;
}

export interface RegisterForm {
  email: string;
  password: string;
  confirmPassword: string;
  name: string;
  tenantName?: string;
}

export interface ForgotPasswordForm {
  email: string;
}

export interface ResetPasswordForm {
  password: string;
  confirmPassword: string;
  token: string;
}

export interface ContactForm {
  phoneNumber: string;
  name?: string;
  email?: string;
  tags: string[];
  customFields: Record<string, unknown>;
  profile: ContactProfile;
}

export interface ChatForm {
  name?: string;
  participantIds: string[];
  type: ChatType;
}

export interface MessageForm {
  chatId: string;
  type: MessageType;
  content: MessageContent;
  mediaIds?: string[];
}

export interface ConnectorForm {
  name: string;
  type: ConnectorType;
  config: ConnectorConfig;
  schedule?: IngestionSchedule;
}

export interface WebhookForm {
  name: string;
  url: string;
  events: WebhookEvent[];
  isActive: boolean;
  retryPolicy: WebhookRetryPolicy;
  headers: Record<string, string>;
}

export interface ApiKeyForm {
  name: string;
  permissions: ApiKeyPermission[];
  expiresAt?: string;
}

export interface UserForm {
  email: string;
  name: string;
  role: UserRole;
  isActive: boolean;
  password?: string;
}

export interface RoleForm {
  name: string;
  description: string;
  permissions: string[];
}

export interface TenantForm {
  name: string;
  slug: string;
  domain?: string;
  settings: TenantSettings;
  limits: TenantLimits;
}

// Real-time events
export interface RealtimeEvent<T = unknown> {
  type: string;
  payload: T;
  timestamp: string;
  tenantId: string;
}

export type RealtimeEventType =
  | 'message:created'
  | 'message:updated'
  | 'message:deleted'
  | 'contact:created'
  | 'contact:updated'
  | 'contact:deleted'
  | 'chat:created'
  | 'chat:updated'
  | 'chat:archived'
  | 'media:created'
  | 'media:deleted'
  | 'ingestion:started'
  | 'ingestion:progress'
  | 'ingestion:completed'
  | 'ingestion:failed'
  | 'notification:created';

// Chart data
export interface ChartDataPoint {
  x: string | number;
  y: number;
  label?: string;
  color?: string;
}

export interface ChartConfig {
  type: 'line' | 'bar' | 'area' | 'pie' | 'donut' | 'radar';
  data: ChartDataPoint[];
  options?: Record<string, unknown>;
}