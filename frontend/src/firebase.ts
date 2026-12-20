import { initializeApp } from 'firebase/app'
import { connectAuthEmulator, getAuth, GoogleAuthProvider, onAuthStateChanged, signInWithCredential, signInWithPopup, signOut } from 'firebase/auth'
import { localBackend } from './runtime'
import { createApi } from './api'
import type { Admin, Api } from './types'

const env = import.meta.env
const config = localBackend ? {
  apiKey: 'demo-enrollments-2027',
  projectId: 'demo-enrollments-2027',
  authDomain: 'demo-enrollments-2027.firebaseapp.com',
  appId: 'demo-enrollments-2027',
} : {
  apiKey: env.VITE_FIREBASE_API_KEY,
  authDomain: env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: env.VITE_FIREBASE_PROJECT_ID,
  appId: env.VITE_FIREBASE_APP_ID,
}
if (Object.values(config).some((value) => !value)) {
  throw new Error('Firebase configuration is missing. Check frontend/.env.local.')
}
const auth = getAuth(initializeApp(config))
if (localBackend) {
  if (!['localhost', '127.0.0.1'].includes(window.location.hostname))
    throw new Error('Local sign-in is available only on localhost.')
  connectAuthEmulator(auth, 'http://127.0.0.1:9099', {disableWarnings: true})
}
const provider = new GoogleAuthProvider()
provider.setCustomParameters({ prompt: 'select_account' })
export async function signIn(asLocalGod = false) {
  if (localBackend) {
    // Firebase Auth Emulator's test Google identity, provisioned by devtools.local_api.
    const identity = JSON.stringify({
      sub: asLocalGod ? 'local-god' : 'local-admin',
      email: asLocalGod ? 'god@example.com' : 'admin@example.com',
      email_verified: true,
    })
    await signInWithCredential(auth, GoogleAuthProvider.credential(identity))
    return
  }
  await signInWithPopup(auth, provider)
}

export function subscribe(set: (state: { api: Api; admin: Admin } | string | null) => void) {
  let revision = 0
  const off = onAuthStateChanged(auth, async (user) => {
    const request = ++revision
    if (!user) return set(null)
    // The first observer event restores a saved user. Later events represent sign-ins.
    const api = createApi(() => user.getIdToken())
    try {
      const admin = await api.login(request === 1)
      if (request === revision) set({ api, admin })
    } catch (e) {
      if (request === revision) set(e instanceof Error ? e.message : 'Sign-in failed.')
    }
  })
  return () => {
    revision++
    off()
  }
}

export const logout = () => signOut(auth)
