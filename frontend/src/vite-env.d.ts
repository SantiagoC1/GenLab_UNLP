/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string
  /** "false" apaga el modo DEV del frontend (debe coincidir con DEV_AUTH del backend). */
  readonly VITE_DEV_AUTH?: string
}
