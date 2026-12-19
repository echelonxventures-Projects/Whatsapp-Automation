import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

interface UIState {
  // Sidebar
  sidebarOpen: boolean;
  sidebarCollapsed: boolean;
  mobileSidebarOpen: boolean;

  // Theme
  theme: 'light' | 'dark' | 'system';

  // Modals
  modals: Record<string, boolean>;

  // Toasts/Notifications
  notifications: Notification[];

  // Loading states
  globalLoading: boolean;
  loadingStates: Record<string, boolean>;

  // Search
  globalSearchQuery: string;
  globalSearchOpen: boolean;

  // Command palette
  commandPaletteOpen: boolean;

  // Actions
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  toggleSidebarCollapse: () => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleMobileSidebar: () => void;
  setMobileSidebarOpen: (open: boolean) => void;

  setTheme: (theme: 'light' | 'dark' | 'system') => void;

  openModal: (id: string) => void;
  closeModal: (id: string) => void;
  closeAllModals: () => void;
  isModalOpen: (id: string) => boolean;

  addNotification: (notification: Omit<Notification, 'id' | 'timestamp'>) => string;
  removeNotification: (id: string) => void;
  clearNotifications: () => void;

  setGlobalLoading: (loading: boolean) => void;
  setLoading: (key: string, loading: boolean) => void;
  isLoading: (key: string) => boolean;

  setGlobalSearchQuery: (query: string) => void;
  setGlobalSearchOpen: (open: boolean) => void;

  toggleCommandPalette: () => void;
  setCommandPaletteOpen: (open: boolean) => void;
}

interface Notification {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message?: string;
  duration?: number;
  action?: { label: string; onClick: () => void };
  timestamp: number;
}

export const useUIStore = create<UIState>()(
  persist(
    (set, get) => ({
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

      toggleSidebar: () =>
        set((state) => ({ sidebarOpen: !state.sidebarOpen })),

      setSidebarOpen: (sidebarOpen) =>
        set({ sidebarOpen }),

      toggleSidebarCollapse: () =>
        set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),

      setSidebarCollapsed: (sidebarCollapsed) =>
        set({ sidebarCollapsed }),

      toggleMobileSidebar: () =>
        set((state) => ({ mobileSidebarOpen: !state.mobileSidebarOpen })),

      setMobileSidebarOpen: (mobileSidebarOpen) =>
        set({ mobileSidebarOpen }),

      setTheme: (theme) =>
        set({ theme }),

      openModal: (id) =>
        set((state) => ({ modals: { ...state.modals, [id]: true } })),

      closeModal: (id) =>
        set((state) => {
          const modals = { ...state.modals };
          delete modals[id];
          return { modals };
        }),

      closeAllModals: () =>
        set({ modals: {} }),

      isModalOpen: (id) =>
        get().modals[id] === true,

      addNotification: (notification) => {
        const id = `notification-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
        const newNotification: Notification = {
          ...notification,
          id,
          timestamp: Date.now(),
        };
        set((state) => ({
          notifications: [...state.notifications, newNotification],
        }));

        // Auto-remove after duration
        if (notification.duration !== 0) {
          setTimeout(() => {
            get().removeNotification(id);
          }, notification.duration ?? 5000);
        }

        return id;
      },

      removeNotification: (id) =>
        set((state) => ({
          notifications: state.notifications.filter((n) => n.id !== id),
        })),

      clearNotifications: () =>
        set({ notifications: [] }),

      setGlobalLoading: (globalLoading) =>
        set({ globalLoading }),

      setLoading: (key, loading) =>
        set((state) => ({
          loadingStates: { ...state.loadingStates, [key]: loading },
        })),

      isLoading: (key) =>
        get().loadingStates[key] === true,

      setGlobalSearchQuery: (globalSearchQuery) =>
        set({ globalSearchQuery }),

      setGlobalSearchOpen: (globalSearchOpen) =>
        set({ globalSearchOpen }),

      toggleCommandPalette: () =>
        set((state) => ({ commandPaletteOpen: !state.commandPaletteOpen })),

      setCommandPaletteOpen: (commandPaletteOpen) =>
        set({ commandPaletteOpen }),
    }),
    {
      name: 'ui-storage',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        theme: state.theme,
      }),
    }
  )
);

// Selectors
export const selectSidebarOpen = (state: UIState) => state.sidebarOpen;
export const selectSidebarCollapsed = (state: UIState) => state.sidebarCollapsed;
export const selectMobileSidebarOpen = (state: UIState) => state.mobileSidebarOpen;
export const selectTheme = (state: UIState) => state.theme;
export const selectModals = (state: UIState) => state.modals;
export const selectNotifications = (state: UIState) => state.notifications;
export const selectGlobalLoading = (state: UIState) => state.globalLoading;
export const selectGlobalSearchQuery = (state: UIState) => state.globalSearchQuery;
export const selectGlobalSearchOpen = (state: UIState) => state.globalSearchOpen;
export const selectCommandPaletteOpen = (state: UIState) => state.commandPaletteOpen;