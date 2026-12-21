/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Where the API lives (Task 11: the Azure Container App). Empty or unset = this page's origin. */
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
