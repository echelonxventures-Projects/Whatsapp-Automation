/// <reference types="vite/client" />
/// <reference types="vitest/globals" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string;
  readonly VITE_ENABLE_ANALYTICS: string;
  readonly VITE_ENABLE_SEARCH: string;
  readonly VITE_ENABLE_WEBHOOKS: string;
  readonly VITE_DEFAULT_PAGE_SIZE: string;
  readonly VITE_REALTIME_ENABLED: string;
  readonly VITE_DEFAULT_THEME: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}