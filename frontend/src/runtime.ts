const configured = import.meta.env.VITE_DATA_MODE || (import.meta.env.PROD ? 'live' : 'local')
const devMode = import.meta.env.DEV && import.meta.env.MODE
export const mode = devMode === 'emulator' ? 'local' : devMode === 'demo' ? 'demo' : configured
export const localBackend = import.meta.env.DEV && mode === 'local'
export const apiBase = localBackend
  ? (import.meta.env.VITE_LOCAL_API_PORT === '8001' ? 'http://127.0.0.1:8001' : 'http://127.0.0.1:8000')
  : (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')
