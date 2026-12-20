import { createContext, useContext, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, type Api, type Admin } from './types'

export interface Session {
  admin: Admin
  api: Api
  demo: boolean
  logout: () => Promise<void>
  notify: (message: string) => void
}

export const Portal = createContext<Session | null>(null)
export function useSession() {
  const session = useContext(Portal)
  if (!session) throw new Error('Sign in to use this workspace.')
  return session
}
export function useApi() {
  return useSession().api
}

export function useIsGod() {
  return useSession().admin.role === 'god'
}

export function useSetup() {
  const api = useApi()
  return useQuery({
    queryKey: ['setup'],
    queryFn: async () => {
      const [config, domains, rounds] = await Promise.all([api.config(), api.domains(), api.rounds()])
      return { config, domains, rounds: rounds.slice().sort((a, b) => a.number - b.number) }
    },
  })
}

export function useCatalog() {
  // The layout mounts protected routes only once the shared setup query is ready.
  return useSetup().data!
}

export function useSettings() {
  const api = useApi()
  const { config } = useCatalog()
  return useQuery({
    queryKey: ['settings', config.current_cycle],
    queryFn: () => api.settings(),
    staleTime: 0,
  })
}

export function useQuestions(round?: number, subdomain?: string) {
  const api = useApi()
  const { config } = useCatalog()
  return useQuery({
    queryKey: ['questions', config.current_cycle, round, subdomain],
    queryFn: () => api.questions(round, subdomain),
  })
}

export function useAction() {
  const client = useQueryClient()
  const { notify } = useSession()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const clear = () => setError('')
  async function run(operation: () => Promise<void>, message: string) {
    if (pending) return false
    clear()
    setPending(true)
    try {
      await operation()
      await client.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'account-counts' })
      notify(message)
      return true
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save. Please try again.')
      if (e instanceof ApiError) {
        if (e.endsSession) window.dispatchEvent(new Event('session-expired'))
        if (e.status === 409 || e.status === 404) void client.invalidateQueries()
      }
      return false
    } finally {
      setPending(false)
    }
  }
  return { run, pending, error, clear }
}
