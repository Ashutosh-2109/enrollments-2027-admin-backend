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
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}
