import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { CheckCircle2, Disc3 } from 'lucide-react'
import '@fontsource-variable/bricolage-grotesque'
import '@fontsource-variable/national-park'
import './styles.css'
import { createApi } from './api'
import { Portal } from './portal'
import { ApiError, type Api, type Admin } from './types'
import Shell from './Shell'
import { localBackend, mode } from './runtime'

const demo = mode === 'demo'
type Account = { admin: Admin; api: Api }
const demoApi = createApi(null)

function Workspace({ account, logout }: { account: Account; logout: () => Promise<void> }) {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({
          onError: (e) => {
            if (e instanceof ApiError && e.endsSession)
              window.dispatchEvent(new Event('session-expired'))
          },
        }),
        defaultOptions: { queries: { retry: false, staleTime: 30000 } },
      }),
  )
  const [toast, setToast] = useState<{ message: string } | null>(null)
  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 3200)
    return () => clearTimeout(timer)
  }, [toast])
  useEffect(() => () => client.clear(), [client])
  return (
    <QueryClientProvider client={client}>
      <Portal.Provider value={{ ...account, demo, logout, notify: (message) => setToast({ message }) }}>
        <Shell />
        {toast && (
          <div className="toast" role="status">
            <CheckCircle2 size={20} />
            {toast.message}
          </div>
        )}
      </Portal.Provider>
    </QueryClientProvider>
  )
}

function App() {
  const [state, setState] = useState<Account | null | string>()
  const [busy, setBusy] = useState(false)
  const enterDemo = async () => setState({ admin: await demoApi.login(false), api: demoApi })
  useEffect(() => {
    if (demo) {
      if (sessionStorage.getItem('demoSignedOut')) setState(null)
      else void enterDemo()
      return
    }
    if (!localBackend && mode !== 'live') {
      setState('Use live or demo mode. Local emulators require the development server.')
      return
    }
    let unsubscribe: (() => void) | undefined
    import('./firebase')
      .then((firebase) => {
        unsubscribe = firebase.subscribe(setState)
      })
      .catch((e) => setState(e.message))
    const expired = () => setState('Admin access expired. Please sign in again.')
    window.addEventListener('session-expired', expired)
    return () => {
      unsubscribe?.()
      window.removeEventListener('session-expired', expired)
    }
  }, [])
  useEffect(() => {
    if (demo || !state || typeof state === 'string') return
    let disposed = false
    let revision = 0
    const refresh = async () => {
      if (document.hidden) return
      const request = ++revision
      try {
        const admin = await state.api.login(true)
        if (!disposed && request === revision && admin.role !== state.admin.role)
          setState(current => current === state ? { ...state, admin } : current)
      } catch (error) {
        if (!disposed && request === revision && error instanceof ApiError && error.endsSession)
          setState(current => current === state ? error.message : current)
      }
    }
    const timer = window.setInterval(refresh, 60000)
    window.addEventListener('focus', refresh)
    window.addEventListener('refresh-access', refresh)
    return () => {
      disposed = true
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      window.removeEventListener('refresh-access', refresh)
    }
  }, [state])
  async function logout() {
    if (!state || typeof state === 'string') return
    setState(undefined)
    window.history.replaceState({}, '', '/')
    let warning = ''
    if (demo) sessionStorage.setItem('demoSignedOut', 'true')
    else {
      try {
        await state.api.logout()
      } catch {
        warning = 'Server logout could not be confirmed. Sign in again to retry.'
      }
      try {
        await (await import('./firebase')).logout()
      } catch {
        warning = 'Local sign-out failed. Close this browser before leaving this device.'
      }
    }
    setState(warning || null)
  }
  async function login(asLocalGod = false) {
    setBusy(true)
    try {
      if (demo) {
        sessionStorage.removeItem('demoSignedOut')
        await enterDemo()
      } else {
        const firebase = await import('./firebase')
        if (typeof state === 'string') await firebase.logout()
        await firebase.signIn(asLocalGod)
      }
    } catch (e) {
      setState(e instanceof Error ? e.message : 'Sign-in failed.')
    } finally {
      setBusy(false)
    }
  }
  if (state && typeof state === 'object') {
    return (
      <BrowserRouter>
        <Workspace key={state.admin.id + '/' + state.admin.role} account={state} logout={logout} />
      </BrowserRouter>
    )
  }
  return (
    <main className="login-screen">
      <section className="panel">
        <Disc3 size={64} fill="var(--yellow)" strokeWidth={1.4} />
        <h1>IEEE-CS Admin</h1>
        {state === undefined ? (
          <p>Opening workspace…</p>
        ) : (
          <>
            <p>
              {localBackend ? 'Choose a local test account. Use fictional student details only.' : demo
                ? 'Explore the portal with sample data saved on this device.'
                : 'Sign in with your registered admin account.'}
            </p>
            {state && (
              <p className="error" role="alert">
                {state}
              </p>
            )}
            <button className="btn primary" onClick={() => void login()} disabled={busy}>
              {busy ? 'Signing in…' : localBackend ? 'Sign in as local admin' : demo ? 'Open demo' : 'Sign in with Google'}
            </button>
            {localBackend && <button className="btn" onClick={() => void login(true)} disabled={busy}>
              Sign in as local super admin
            </button>}
          </>
        )}
      </section>
    </main>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
