export interface CatalogItem {
  code: string
  name: string
  desc: string
}

export interface Domain extends CatalogItem {
  subdomains: Subdomain[]
}

export interface Subdomain extends CatalogItem {
  domain_code: string
}

export interface Round {
  number: number
  cycle: number
  status: 'draft' | 'active' | 'closed'
}

export interface Question {
  id: string
  cycle: number
  round_number: number
  subdomain_code: string
  type: 'mcq' | 'subjective'
  question: string
  options: Record<string, string> | null
  correct: string | null
  timed: boolean
  time_seconds: number | null
}

export type QuestionInput = Omit<Question, 'id' | 'cycle' | 'round_number' | 'subdomain_code'> & {
  round: number
  subdomain: string
}

export interface Config {
  current_cycle: number
  flags: { enrollment_open: boolean; domain_selection_enabled: boolean }
  published_rounds?: number[]
}

export interface RoundResult {
  cycle: number
  round_number: number
  application_id: string
  user_id: string | null
  subdomain_code: string | null
  score: number
  status: 'pending' | 'qualified' | 'disqualified'
}

export interface CutoffResult {
  round_number: number
  subdomain: string
  cutoff: number
  qualified: number
  disqualified: number
  skipped: number
}

export interface EnrollmentSettings {
  enrollment_open: boolean
  domain_selection_enabled: boolean
  published_rounds: number[]
}

export type SettingsSnapshot = Omit<EnrollmentSettings, 'published_rounds'> & {
  published_rounds: number[] | null
}

export interface Admin {
  id: string
  name: string
  email: string
}

export interface AccountCounts {
  students: number
  admins: number
}

export interface Api {
  login(isRestore: boolean): Promise<Admin>
  config(): Promise<Config>
  counts(): Promise<AccountCounts>
  domains(): Promise<Domain[]>
  rounds(): Promise<Round[]>
  questions(round?: number, subdomain?: string): Promise<Question[]>
  saveDomain(value: CatalogItem, editing: boolean): Promise<void>
  deleteDomain(code: string): Promise<void>
  saveSubdomain(domainCode: string, value: CatalogItem, editing: boolean): Promise<void>
  deleteSubdomain(domainCode: string, code: string): Promise<void>
  createRound(number: number): Promise<void>
  updateRound(number: number, status: Round['status']): Promise<void>
  deleteRound(number: number): Promise<void>
  saveQuestion(value: QuestionInput, id?: string): Promise<void>
  deleteQuestion(question: Question): Promise<void>
  results(round: number): Promise<RoundResult[]>
  userResults(round: number, userId: string): Promise<RoundResult[]>
  saveResult(round: number, applicationId: string, userId: string, score: number): Promise<void>
  applyCutoff(round: number, subdomain: string, cutoff: number): Promise<CutoffResult>
  settings(): Promise<SettingsSnapshot>
  saveSettings(settings: Partial<EnrollmentSettings>): Promise<EnrollmentSettings>
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}
