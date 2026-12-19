import { demoApi } from './demo'
import type { AccountCounts } from './types'
import { ApiError, type Admin, type Api, type Config, type CutoffResult, type Domain, type EnrollmentSettings, type Question, type Round, type RoundResult } from './types'

export { ApiError, type Api } from './types'

const messages: Record<string, string> = {
  not_listed: 'This Google account does not have admin access.',
  invalid_token: 'Your session expired. Sign in again.',
  email_domain_not_allowed: 'Sign in with an approved university account.',
  email_not_verified: 'Verify your email address before signing in.',
  google_sign_in_required: 'Use Google to sign in.',
  auth_unavailable: 'Sign-in is unavailable. Try again later.',
  domain_has_subdomains: 'Remove the subdomains first.',
  another_round_active: 'Close the active round before starting another one.',
  invalid_status_transition: 'This status change is unavailable. Refresh the rounds list.',
  round_has_questions: 'Remove the questions from this round first.',
  round_not_draft: 'Only draft rounds allow this action.',
}

function detailMessage(detail: unknown, status: number): string {
  if (typeof detail === 'string' && detail) {
    return messages[detail] ?? detail[0].toUpperCase() + detail.slice(1).replaceAll('_', ' ')
  }
  if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') {
    const field = detail[0].loc?.at(-1)
    return field ? `${field}: ${detail[0].msg}` : detail[0].msg
  }
  return `The server could not complete this request (HTTP ${status}).`
}

function questionParams(round?: number, subdomain?: string) {
  const params = new URLSearchParams()
  if (round !== undefined) params.set('round', String(round))
  if (subdomain) params.set('subdomain', subdomain)
  return params.size ? `?${params}` : ''
}

const segment = encodeURIComponent

type FlagsResponse = {
  current_cycle: number
  enrollment_open: boolean
  domain_selection_enabled: boolean
  published_rounds: string
}

function parseFlags(flags: FlagsResponse): EnrollmentSettings {
  const parts = typeof flags.published_rounds === 'string' && flags.published_rounds.trim()
    ? flags.published_rounds.split(',').map((part) => part.trim()) : []
  if (typeof flags.enrollment_open !== 'boolean' || typeof flags.domain_selection_enabled !== 'boolean' ||
      typeof flags.published_rounds !== 'string' || parts.some((part) => !/^[0-9]{1,2}$/.test(part) || Number(part) < 1)) {
    throw new ApiError(502, 'The settings response does not match the backend format. Check the current settings before saving again.')
  }
  return {
    enrollment_open: flags.enrollment_open,
    domain_selection_enabled: flags.domain_selection_enabled,
    published_rounds: [...new Set(parts.map(Number))].sort((a, b) => a - b),
  }
}

export function createApi(getToken: (() => Promise<string>) | null): Api {
  if (!getToken) return demoApi
  const base = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')
  let lastFlags: { cycle: number; values: EnrollmentSettings } | null = null

  async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
    const headers = new Headers()
    if (body !== undefined) headers.set('Content-Type', 'application/json')
    if (getToken && path !== '/config') headers.set('Authorization', `Bearer ${await getToken()}`)

    let response: Response
    try {
      response = await fetch(base + path, {
        method,
        headers,
        body: JSON.stringify(body),
        cache: 'no-store',
        signal: AbortSignal.timeout(20000),
      })
    } catch {
      throw new ApiError(0, 'Could not reach the enrollment server. Check your connection and try again.')
    }
    if (response.status === 204) return undefined as T
    const data = await response.json().catch(() => null)
    if (!response.ok) throw new ApiError(response.status, detailMessage(data?.detail, response.status))
    if (data === null) throw new ApiError(502, 'Unexpected server response. Check the API address.')
    return data
  }

  async function write(path: string, method: 'POST' | 'PUT' | 'DELETE', body?: unknown) {
    await request(path, method, body)
  }

  return {
    async login(isRestore) {
      const data = await request<{ status: string; user?: Admin }>(
        isRestore ? '/admin/me' : '/admin/login',
        isRestore ? 'GET' : 'POST',
      )
      // Both endpoints can report a denied login in a successful HTTP response.
      if (data.status !== 'registered' || !data.user) throw new ApiError(403, messages.not_listed)
      return data.user
    },
    config: () => request<Config>('/config'),
    counts: () => request<AccountCounts>('/admin/counts'),
    domains: () => request<Domain[]>('/admin/domains'),
    rounds: () => request<Round[]>('/admin/rounds'),
    questions: (round, subdomain) =>
      request<Question[]>('/admin/questions' + questionParams(round, subdomain)),

    saveDomain({ code, name, desc }, editing) {
      return editing
        ? write(`/admin/domain/${segment(code)}`, 'PUT', { name, desc })
        : write('/admin/domain', 'POST', { code, name, desc })
    },
    deleteDomain: (code) => write(`/admin/domain/${segment(code)}`, 'DELETE'),
    saveSubdomain(parent, { code, name, desc }, editing) {
      return write(`/admin/domain/${segment(parent)}/subdomain/${segment(code)}`, editing ? 'PUT' : 'POST', {
        name,
        desc,
      })
    },
    deleteSubdomain: (parent, code) =>
      write(`/admin/domain/${segment(parent)}/subdomain/${segment(code)}`, 'DELETE'),

    createRound: (number) => write(`/admin/round/${number}`, 'POST'),
    updateRound: (number, status) => write(`/admin/round/${number}`, 'PUT', { status }),
    deleteRound: (number) => write(`/admin/round/${number}`, 'DELETE'),

    saveQuestion(value, id) {
      if (!id) return write('/admin/question', 'POST', value)
      // The composite key belongs in the URL on replace and delete.
      const { round, subdomain, ...fields } = value
      return write(`/admin/question/${segment(id)}${questionParams(round, subdomain)}`, 'PUT', fields)
    },
    deleteQuestion: ({ id, round_number, subdomain_code }) =>
      write(`/admin/question/${segment(id)}${questionParams(round_number, subdomain_code)}`, 'DELETE'),

    results: (round) => request<RoundResult[]>(`/admin/results/round/${round}`),
    userResults: (round, userId) =>
      request<RoundResult[]>(`/admin/results/round/${round}/user/${segment(userId)}`),
    saveResult: (round, applicationId, userId, score) =>
      write(`/admin/results/round/${round}/application/${segment(applicationId)}`, 'POST', {
        user_id: userId,
        score,
      }),
    applyCutoff: (round, subdomain, cutoff) =>
      request<CutoffResult>(`/admin/results/round/${round}/apply-cutoff`, 'POST', { subdomain, cutoff }),
    async settings() {
      const config = await request<Config>('/config')
      return {
        ...config.flags,
        published_rounds: lastFlags?.cycle === config.current_cycle ? lastFlags.values.published_rounds : null,
      }
    },
    async saveSettings(settings) {
      const flags = await request<FlagsResponse>('/admin/flags', 'PUT', settings)
      const values = parseFlags(flags)
      lastFlags = { cycle: flags.current_cycle, values }
      return values
    },
  }
}
