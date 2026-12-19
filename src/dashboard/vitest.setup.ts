import '@testing-library/jest-dom';
import { vi } from 'vitest';

// Mock next-themes
vi.mock('next-themes', () => ({
  useTheme: () => ({
    theme: 'light',
    setTheme: vi.fn(),
    themes: ['light', 'dark', 'system'],
  }),
  ThemeProvider: ({ children }: { children: React.ReactNode }) => children,
}));

// Mock react-hot-toast
vi.mock('react-hot-toast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    loading: vi.fn(),
    dismiss: vi.fn(),
  },
  Toaster: () => null,
}));

// Mock react-router-dom
vi.mock('react-router-dom', () => ({
  ...vi.requireActual('react-router-dom'),
  useNavigate: () => vi.fn(),
  useLocation: () => ({ pathname: '/', search: '', hash: '', state: null }),
  useParams: () => ({}),
  useSearchParams: () => [new URLSearchParams(), vi.fn()],
  Link: ({ children, to, ...props }: any) => <a href={to} {...props}>{children}</a>,
  NavLink: ({ children, to, ...props }: any) => <a href={to} {...props}>{children}</a>,
}));

// Mock TanStack Query
vi.mock('@tanstack/react-query', () => ({
  ...vi.requireActual('@tanstack/react-query'),
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: () => ({
    invalidateQueries: vi.fn(),
    setQueryData: vi.fn(),
    getQueryData: vi.fn(),
  }),
  QueryClientProvider: ({ children }: { children: React.ReactNode }) => children,
}));

// Mock Zustand stores
vi.mock('@/store/authStore', () => ({
  useAuthStore: vi.fn(() => ({
    user: null,
    tenant: null,
    isAuthenticated: true,
    isLoading: false,
    accessToken: 'test-token',
    refreshToken: 'test-refresh',
    setAuth: vi.fn(),
    setUser: vi.fn(),
    setTenant: vi.fn(),
    updateUser: vi.fn(),
    updatePreferences: vi.fn(),
    logout: vi.fn(),
    setLoading: vi.fn(),
    setError: vi.fn(),
    clearError: vi.fn(),
  })),
}));

vi.mock('@/store/uiStore', () => ({
  useUIStore: vi.fn(() => ({
    sidebarOpen: true,
    sidebarCollapsed: false,
    mobileSidebarOpen: false,
    theme: 'system',
    modals: {},
    notifications: [],
    globalLoading: false,
    loadingStates: {},
    globalSearchQuery: '',
    globalSearchOpen: false,
    commandPaletteOpen: false,
    toggleSidebar: vi.fn(),
    setSidebarOpen: vi.fn(),
    toggleSidebarCollapse: vi.fn(),
    setSidebarCollapsed: vi.fn(),
    toggleMobileSidebar: vi.fn(),
    setMobileSidebarOpen: vi.fn(),
    setTheme: vi.fn(),
    openModal: vi.fn(),
    closeModal: vi.fn(),
    closeAllModals: vi.fn(),
    isModalOpen: vi.fn(),
    addNotification: vi.fn(),
    removeNotification: vi.fn(),
    clearNotifications: vi.fn(),
    setGlobalLoading: vi.fn(),
    setLoading: vi.fn(),
    isLoading: vi.fn(),
    setGlobalSearchQuery: vi.fn(),
    setGlobalSearchOpen: vi.fn(),
    toggleCommandPalette: vi.fn(),
    setCommandPaletteOpen: vi.fn(),
  })),
}));

vi.mock('@/store/dataStore', () => ({
  useDataStore: vi.fn(() => ({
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
    addRecentContact: vi.fn(),
    addRecentChat: vi.fn(),
    addRecentMessage: vi.fn(),
    setSelectedContact: vi.fn(),
    setSelectedChat: vi.fn(),
    setSelectedMessage: vi.fn(),
    toggleMediaSelection: vi.fn(),
    selectAllMedia: vi.fn(),
    clearMediaSelection: vi.fn(),
    toggleConnectorSelection: vi.fn(),
    selectAllConnectors: vi.fn(),
    clearConnectorSelection: vi.fn(),
    toggleJobSelection: vi.fn(),
    selectAllJobs: vi.fn(),
    clearJobSelection: vi.fn(),
    setContactFilters: vi.fn(),
    setChatFilters: vi.fn(),
    setMessageFilters: vi.fn(),
    setMediaFilters: vi.fn(),
    setIngestionFilters: vi.fn(),
    setJobFilters: vi.fn(),
    setTableState: vi.fn(),
    getTableState: vi.fn(),
    setDraftContact: vi.fn(),
    setDraftChat: vi.fn(),
    setDraftMessage: vi.fn(),
    setDraftConnector: vi.fn(),
    clearDrafts: vi.fn(),
  })),
}));

vi.mock('@/store/realtimeStore', () => ({
  useRealtimeStore: vi.fn(() => ({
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
    connect: vi.fn(),
    disconnect: vi.fn(),
    setConnected: vi.fn(),
    setConnectionError: vi.fn(),
    addMessageEvent: vi.fn(),
    addContactEvent: vi.fn(),
    addChatEvent: vi.fn(),
    addMediaEvent: vi.fn(),
    addIngestionEvent: vi.fn(),
    addNotificationEvent: vi.fn(),
    clearMessageEvents: vi.fn(),
    clearContactEvents: vi.fn(),
    clearChatEvents: vi.fn(),
    clearMediaEvents: vi.fn(),
    clearIngestionEvents: vi.fn(),
    clearNotificationEvents: vi.fn(),
    incrementUnreadMessages: vi.fn(),
    decrementUnreadMessages: vi.fn(),
    setUnreadMessages: vi.fn(),
    incrementUnreadNotifications: vi.fn(),
    decrementUnreadNotifications: vi.fn(),
    setUnreadNotifications: vi.fn(),
  })),
}));

// Global test utilities
global.ResizeObserver = vi.fn().mockImplementation(() => ({
  observe: vi.fn(),
  unobserve: vi.fn(),
  disconnect: vi.fn(),
}));

global.IntersectionObserver = vi.fn().mockImplementation(() => ({
  observe: vi.fn(),
  unobserve: vi.fn(),
  disconnect: vi.fn(),
}));

// Mock matchMedia
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

// Mock scrollTo
window.scrollTo = vi.fn();