import { create } from 'zustand';
import type { Contact, Chat, Message, MediaItem, IngestionConnector, IngestionJob } from '@/types';

interface DataState {
  // Recently viewed items
  recentContacts: Contact[];
  recentChats: Chat[];
  recentMessages: Message[];

  // Selected items
  selectedContactId: string | null;
  selectedChatId: string | null;
  selectedMessageId: string | null;
  selectedMediaIds: string[];
  selectedConnectorIds: string[];
  selectedJobIds: string[];

  // Filters (persisted per page)
  contactFilters: Record<string, unknown>;
  chatFilters: Record<string, unknown>;
  messageFilters: Record<string, unknown>;
  mediaFilters: Record<string, unknown>;
  ingestionFilters: Record<string, unknown>;
  jobFilters: Record<string, unknown>;

  // Table state
  tableStates: Record<string, { page: number; pageSize: number; sortBy?: string; sortOrder?: 'asc' | 'desc' }>;

  // Draft forms
  draftContact: Partial<Contact> | null;
  draftChat: Partial<Chat> | null;
  draftMessage: Partial<Message> | null;
  draftConnector: Partial<IngestionConnector> | null;

  // Actions
  addRecentContact: (contact: Contact) => void;
  addRecentChat: (chat: Chat) => void;
  addRecentMessage: (message: Message) => void;

  setSelectedContact: (id: string | null) => void;
  setSelectedChat: (id: string | null) => void;
  setSelectedMessage: (id: string | null) => void;
  toggleMediaSelection: (id: string) => void;
  selectAllMedia: (ids: string[]) => void;
  clearMediaSelection: () => void;
  toggleConnectorSelection: (id: string) => void;
  selectAllConnectors: (ids: string[]) => void;
  clearConnectorSelection: () => void;
  toggleJobSelection: (id: string) => void;
  selectAllJobs: (ids: string[]) => void;
  clearJobSelection: () => void;

  setContactFilters: (filters: Record<string, unknown>) => void;
  setChatFilters: (filters: Record<string, unknown>) => void;
  setMessageFilters: (filters: Record<string, unknown>) => void;
  setMediaFilters: (filters: Record<string, unknown>) => void;
  setIngestionFilters: (filters: Record<string, unknown>) => void;
  setJobFilters: (filters: Record<string, unknown>) => void;

  setTableState: (key: string, state: { page: number; pageSize: number; sortBy?: string; sortOrder?: 'asc' | 'desc' }) => void;
  getTableState: (key: string) => { page: number; pageSize: number; sortBy?: string; sortOrder?: 'asc' | 'desc' } | undefined;

  setDraftContact: (contact: Partial<Contact> | null) => void;
  setDraftChat: (chat: Partial<Chat> | null) => void;
  setDraftMessage: (message: Partial<Message> | null) => void;
  setDraftConnector: (connector: Partial<IngestionConnector> | null) => void;

  clearDrafts: () => void;
}

const MAX_RECENT = 10;

export const useDataStore = create<DataState>((set, get) => ({
  recentContacts: [],
  recentChats: [],
  recentMessages: [],

  selectedContactId: null,
  selectedChatId: null,
  selectedMessageId: null,
  selectedMediaIds: [],
  selectedConnectorIds: [],
  selectedJobIds: [],

  contactFilters: {},
  chatFilters: {},
  messageFilters: {},
  mediaFilters: {},
  ingestionFilters: {},
  jobFilters: {},

  tableStates: {},

  draftContact: null,
  draftChat: null,
  draftMessage: null,
  draftConnector: null,

  addRecentContact: (contact) =>
    set((state) => {
      const filtered = state.recentContacts.filter((c) => c.id !== contact.id);
      return { recentContacts: [contact, ...filtered].slice(0, MAX_RECENT) };
    }),

  addRecentChat: (chat) =>
    set((state) => {
      const filtered = state.recentChats.filter((c) => c.id !== chat.id);
      return { recentChats: [chat, ...filtered].slice(0, MAX_RECENT) };
    }),

  addRecentMessage: (message) =>
    set((state) => {
      const filtered = state.recentMessages.filter((m) => m.id !== message.id);
      return { recentMessages: [message, ...filtered].slice(0, MAX_RECENT) };
    }),

  setSelectedContact: (selectedContactId) =>
    set({ selectedContactId }),

  setSelectedChat: (selectedChatId) =>
    set({ selectedChatId }),

  setSelectedMessage: (selectedMessageId) =>
    set({ selectedMessageId }),

  toggleMediaSelection: (id) =>
    set((state) => ({
      selectedMediaIds: state.selectedMediaIds.includes(id)
        ? state.selectedMediaIds.filter((i) => i !== id)
        : [...state.selectedMediaIds, id],
    })),

  selectAllMedia: (ids) =>
    set({ selectedMediaIds: ids }),

  clearMediaSelection: () =>
    set({ selectedMediaIds: [] }),

  toggleConnectorSelection: (id) =>
    set((state) => ({
      selectedConnectorIds: state.selectedConnectorIds.includes(id)
        ? state.selectedConnectorIds.filter((i) => i !== id)
        : [...state.selectedConnectorIds, id],
    })),

  selectAllConnectors: (ids) =>
    set({ selectedConnectorIds: ids }),

  clearConnectorSelection: () =>
    set({ selectedConnectorIds: [] }),

  toggleJobSelection: (id) =>
    set((state) => ({
      selectedJobIds: state.selectedJobIds.includes(id)
        ? state.selectedJobIds.filter((i) => i !== id)
        : [...state.selectedJobIds, id],
    })),

  selectAllJobs: (ids) =>
    set({ selectedJobIds: ids }),

  clearJobSelection: () =>
    set({ selectedJobIds: [] }),

  setContactFilters: (contactFilters) =>
    set({ contactFilters }),

  setChatFilters: (chatFilters) =>
    set({ chatFilters }),

  setMessageFilters: (messageFilters) =>
    set({ messageFilters }),

  setMediaFilters: (mediaFilters) =>
    set({ mediaFilters }),

  setIngestionFilters: (ingestionFilters) =>
    set({ ingestionFilters }),

  setJobFilters: (jobFilters) =>
    set({ jobFilters }),

  setTableState: (key, state) =>
    set((prev) => ({
      tableStates: { ...prev.tableStates, [key]: state },
    })),

  getTableState: (key) =>
    get().tableStates[key],

  setDraftContact: (draftContact) =>
    set({ draftContact }),

  setDraftChat: (draftChat) =>
    set({ draftChat }),

  setDraftMessage: (draftMessage) =>
    set({ draftMessage }),

  setDraftConnector: (draftConnector) =>
    set({ draftConnector }),

  clearDrafts: () =>
    set({
      draftContact: null,
      draftChat: null,
      draftMessage: null,
      draftConnector: null,
    }),
}));

// Selectors
export const selectRecentContacts = (state: DataState) => state.recentContacts;
export const selectRecentChats = (state: DataState) => state.recentChats;
export const selectRecentMessages = (state: DataState) => state.recentMessages;
export const selectSelectedContactId = (state: DataState) => state.selectedContactId;
export const selectSelectedChatId = (state: DataState) => state.selectedChatId;
export const selectSelectedMessageId = (state: DataState) => state.selectedMessageId;
export const selectSelectedMediaIds = (state: DataState) => state.selectedMediaIds;
export const selectSelectedConnectorIds = (state: DataState) => state.selectedConnectorIds;
export const selectSelectedJobIds = (state: DataState) => state.selectedJobIds;