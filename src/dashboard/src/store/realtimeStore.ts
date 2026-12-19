import { create } from 'zustand';
import type { RealtimeEvent, Message, Contact, Chat, MediaItem, IngestionJob } from '@/types';

interface RealtimeState {
  isConnected: boolean;
  connectionError: string | null;
  eventSource: EventSource | null;

  // Event queues
  messageEvents: RealtimeEvent<Message>[];
  contactEvents: RealtimeEvent<Contact>[];
  chatEvents: RealtimeEvent<Chat>[];
  mediaEvents: RealtimeEvent<MediaItem>[];
  ingestionEvents: RealtimeEvent<IngestionJob>[];
  notificationEvents: RealtimeEvent[];

  // Unread counts
  unreadMessageCount: number;
  unreadNotificationCount: number;

  // Actions
  connect: (onMessage: (event: RealtimeEvent) => void) => void;
  disconnect: () => void;
  setConnected: (connected: boolean) => void;
  setConnectionError: (error: string | null) => void;

  addMessageEvent: (event: RealtimeEvent<Message>) => void;
  addContactEvent: (event: RealtimeEvent<Contact>) => void;
  addChatEvent: (event: RealtimeEvent<Chat>) => void;
  addMediaEvent: (event: RealtimeEvent<MediaItem>) => void;
  addIngestionEvent: (event: RealtimeEvent<IngestionJob>) => void;
  addNotificationEvent: (event: RealtimeEvent) => void;

  clearMessageEvents: () => void;
  clearContactEvents: () => void;
  clearChatEvents: () => void;
  clearMediaEvents: () => void;
  clearIngestionEvents: () => void;
  clearNotificationEvents: () => void;

  incrementUnreadMessages: (count?: number) => void;
  decrementUnreadMessages: (count?: number) => void;
  setUnreadMessages: (count: number) => void;

  incrementUnreadNotifications: (count?: number) => void;
  decrementUnreadNotifications: (count?: number) => void;
  setUnreadNotifications: (count: number) => void;
}

const MAX_EVENTS = 100;

export const useRealtimeStore = create<RealtimeState>((set, get) => ({
  isConnected: false,
  connectionError: null,
  eventSource: null,

  messageEvents: [],
  contactEvents: [],
  chatEvents: [],
  mediaEvents: [],
  ingestionEvents: [],
  notificationEvents: [],

  unreadMessageCount: 0,
  unreadNotificationCount: 0,

  connect: (onMessage) => {
    const { eventSource } = get();
    if (eventSource) {
      eventSource.close();
    }

    // Import apiClient dynamically to avoid circular dependency
    import('@/api/client').then(({ apiClient }) => {
      const newEventSource = apiClient.connectRealtime(
        (event) => {
          onMessage(event);

          // Route to appropriate queue
          switch (event.type) {
            case 'message:created':
            case 'message:updated':
            case 'message:deleted':
              get().addMessageEvent(event);
              get().incrementUnreadMessages();
              break;
            case 'contact:created':
            case 'contact:updated':
            case 'contact:deleted':
              get().addContactEvent(event);
              break;
            case 'chat:created':
            case 'chat:updated':
            case 'chat:archived':
              get().addChatEvent(event);
              break;
            case 'media:created':
            case 'media:deleted':
              get().addMediaEvent(event);
              break;
            case 'ingestion:started':
            case 'ingestion:progress':
            case 'ingestion:completed':
            case 'ingestion:failed':
              get().addIngestionEvent(event);
              break;
            case 'notification:created':
              get().addNotificationEvent(event);
              get().incrementUnreadNotifications();
              break;
          }
        },
        (error) => {
          console.error('Realtime connection error:', error);
          get().setConnectionError('Connection lost. Reconnecting...');
          get().setConnected(false);

          // Attempt to reconnect after 5 seconds
          setTimeout(() => {
            get().connect(onMessage);
          }, 5000);
        }
      );

      set({ eventSource: newEventSource, isConnected: true, connectionError: null });
    });
  },

  disconnect: () =>
    set((state) => {
      if (state.eventSource) {
        state.eventSource.close();
      }
      return { eventSource: null, isConnected: false };
    }),

  setConnected: (isConnected) =>
    set({ isConnected }),

  setConnectionError: (connectionError) =>
    set({ connectionError }),

  addMessageEvent: (event) =>
    set((state) => ({
      messageEvents: [event, ...state.messageEvents].slice(0, MAX_EVENTS),
    })),

  addContactEvent: (event) =>
    set((state) => ({
      contactEvents: [event, ...state.contactEvents].slice(0, MAX_EVENTS),
    })),

  addChatEvent: (event) =>
    set((state) => ({
      chatEvents: [event, ...state.chatEvents].slice(0, MAX_EVENTS),
    })),

  addMediaEvent: (event) =>
    set((state) => ({
      mediaEvents: [event, ...state.mediaEvents].slice(0, MAX_EVENTS),
    })),

  addIngestionEvent: (event) =>
    set((state) => ({
      ingestionEvents: [event, ...state.ingestionEvents].slice(0, MAX_EVENTS),
    })),

  addNotificationEvent: (event) =>
    set((state) => ({
      notificationEvents: [event, ...state.notificationEvents].slice(0, MAX_EVENTS),
    })),

  clearMessageEvents: () =>
    set({ messageEvents: [] }),

  clearContactEvents: () =>
    set({ contactEvents: [] }),

  clearChatEvents: () =>
    set({ chatEvents: [] }),

  clearMediaEvents: () =>
    set({ mediaEvents: [] }),

  clearIngestionEvents: () =>
    set({ ingestionEvents: [] }),

  clearNotificationEvents: () =>
    set({ notificationEvents: [] }),

  incrementUnreadMessages: (count = 1) =>
    set((state) => ({
      unreadMessageCount: state.unreadMessageCount + count,
    })),

  decrementUnreadMessages: (count = 1) =>
    set((state) => ({
      unreadMessageCount: Math.max(0, state.unreadMessageCount - count),
    })),

  setUnreadMessages: (unreadMessageCount) =>
    set({ unreadMessageCount }),

  incrementUnreadNotifications: (count = 1) =>
    set((state) => ({
      unreadNotificationCount: state.unreadNotificationCount + count,
    })),

  decrementUnreadNotifications: (count = 1) =>
    set((state) => ({
      unreadNotificationCount: Math.max(0, state.unreadNotificationCount - count),
    })),

  setUnreadNotifications: (unreadNotificationCount) =>
    set({ unreadNotificationCount }),
}));

// Selectors
export const selectIsConnected = (state: RealtimeState) => state.isConnected;
export const selectConnectionError = (state: RealtimeState) => state.connectionError;
export const selectMessageEvents = (state: RealtimeState) => state.messageEvents;
export const selectContactEvents = (state: RealtimeState) => state.contactEvents;
export const selectChatEvents = (state: RealtimeState) => state.chatEvents;
export const selectMediaEvents = (state: RealtimeState) => state.mediaEvents;
export const selectIngestionEvents = (state: RealtimeState) => state.ingestionEvents;
export const selectNotificationEvents = (state: RealtimeState) => state.notificationEvents;
export const selectUnreadMessageCount = (state: RealtimeState) => state.unreadMessageCount;
export const selectUnreadNotificationCount = (state: RealtimeState) => state.unreadNotificationCount;