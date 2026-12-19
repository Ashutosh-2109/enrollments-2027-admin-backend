import { ApiError, type Api, type CatalogItem, type Domain, type EnrollmentSettings, type Question, type Round, type RoundResult } from './types'

const cycle = 2027
const key = 'ieeecs.admin.demo.v1'
const sampleApplications = [
  { application_id: 'APP-125', user_id: 'STU-125', subdomain_code: 'WEB' },
]
type State = {
  domains: Domain[]
  rounds: Round[]
  questions: Question[]
  results: RoundResult[]
  settings: EnrollmentSettings
}

function domain(code: string, name: string, desc: string, children: Record<string, string>): Domain {
  return {
    code,
    name,
    desc,
    subdomains: Object.entries(children).map(([id, label]) => ({
      code: id,
      name: label,
      domain_code: code,
      desc: '',
    })),
  }
}

function seed(): State {
  const domains = [
    domain('TECH', 'Technical', 'Build applications, solve problems and explore AI.', {
      WEB: 'Web Development',
      APP: 'App Development',
      CC: 'Competitive Coding',
      AIML: 'AI & ML',
    }),
    domain('DESIGN', 'Design', 'Shape the chapter’s digital and visual identity.', {
      UIUX: 'UI/UX Design',
      VIDEO: 'Video Editing',
    }),
    domain('MGMT', 'Management', 'Organize events and connect with our community.', {
      EVENTS: 'Events',
      PNM: 'Publicity and Marketing',
    }),
  ]
  const rounds: Round[] = [
    { number: 1, cycle, status: 'closed' },
    { number: 2, cycle, status: 'active' },
    { number: 3, cycle, status: 'draft' },
  ]
  const questions: Question[] = []
  function add(
    code: string,
    prompt: string,
    choices: string[],
    correct: string,
    task: string,
    interview: string,
  ) {
    const common = { cycle, subdomain_code: code }
    questions.push({
      ...common,
      id: code + '-1',
      round_number: 1,
      type: 'mcq',
      question: prompt,
      options: Object.fromEntries(choices.map((choice, i) => ['ABCD'[i], choice])),
      correct,
      timed: true,
      time_seconds: 30,
    })
    for (const [index, question] of [task, interview].entries()) {
      const round = index + 2
      questions.push({
        ...common,
        id: code + '-' + round,
        round_number: round,
        type: 'subjective',
        question,
        options: null,
        correct: null,
        timed: false,
        time_seconds: null,
      })
    }
  }
  add(
    'WEB',
    'Which HTTP status indicates a missing resource?',
    ['200', '302', '404', '500'],
    'C',
    'Build a responsive event registration page and share your repository.',
    'How would you prevent duplicate form submissions?',
  )
  add(
    'APP',
    'Which language is commonly used with Flutter?',
    ['Swift', 'Dart', 'Java', 'Kotlin'],
    'B',
    'Prototype a campus event calendar with offline access.',
    'How would you sync local edits after a network outage?',
  )
  add(
    'CC',
    'Which data structure follows first in, first out?',
    ['Stack', 'Queue', 'Heap', 'Tree'],
    'B',
    'Find the longest substring without repeating characters and explain your approach.',
    'When is a linear scan preferable to sorting?',
  )
  add(
    'AIML',
    'Which task predicts a continuous value?',
    ['Clustering', 'Classification', 'Regression', 'Tokenization'],
    'C',
    'Compare two approaches to predicting event turnout.',
    'How would you detect data leakage in a training pipeline?',
  )
  add(
    'UIUX',
    'What does a wireframe primarily describe?',
    ['Page structure', 'Final copy', 'Brand palette', 'Typography'],
    'A',
    'Design a mobile event check-in flow and share a prototype.',
    'How would you test whether students understand your navigation?',
  )
  add(
    'VIDEO',
    'What does FPS measure in a video?',
    ['Audio bitrate', 'Resolution', 'File size', 'Frame rate'],
    'D',
    'Edit a 30-second teaser for a student hackathon.',
    'How would you adapt a horizontal trailer for a vertical feed?',
  )
  add(
    'EVENTS',
    'Which document lists the timed sequence of an event?',
    ['Invoice', 'Run of show', 'Survey', 'Budget'],
    'B',
    'Plan the schedule and volunteer roles for a one-day workshop.',
    'A speaker cancels at short notice. How would you adapt the agenda?',
  )
  add(
    'PNM',
    'Which metric counts unique accounts that saw a post?',
    ['Reach', 'Impressions', 'Likes', 'Shares'],
    'A',
    'Write a three-post campaign for the chapter’s recruitment week.',
    'How would you connect a campaign to completed registrations?',
  )
  const results: RoundResult[] = [
    ['APP-104', 'STU-104', 'WEB', 86, 'qualified'],
    ['APP-108', 'STU-108', 'CC', 79, 'qualified'],
    ['APP-112', 'STU-112', 'WEB', 72, 'pending'],
    ['APP-117', 'STU-117', 'CC', 61, 'disqualified'],
    ['APP-121', 'STU-121', 'AIML', 54, 'pending'],
  ].map(([application, user, subdomain, score, status]) => ({
    cycle,
    round_number: 1,
    application_id: String(application),
    user_id: String(user),
    subdomain_code: String(subdomain),
    score: Number(score),
    status: status as RoundResult['status'],
  }))
  return {
    domains, rounds, questions, results,
    settings: { enrollment_open: true, domain_selection_enabled: true, published_rounds: [] },
  }
}

// Read a fresh snapshot for each call so mutations never alter cached query data.
function read(): State {
  const saved = localStorage.getItem(key)
  if (!saved) return seed()
  const state = JSON.parse(saved) as State
  // Older demo snapshots predate results and settings.
  state.results ??= []
  state.settings ??= { enrollment_open: true, domain_selection_enabled: true, published_rounds: [] }
  return state
}

function write(state: State) {
  localStorage.setItem(key, JSON.stringify(state))
}

function required<T>(item: T | undefined, label: string): T {
  if (!item) throw new ApiError(404, label + ' not found.')
  return item
}

function saveItem<T extends CatalogItem>(items: T[], value: T, editing: boolean) {
  const { code, name, desc } = value
  if (!name.trim() || !code.trim() || /[#/]/.test(code))
    throw new ApiError(422, 'Enter a valid name and code.')
  const existing = items.find((item) => item.code === code)
  if (editing) {
    Object.assign(required(existing, 'Item'), { name, desc })
  } else {
    if (existing) throw new ApiError(409, 'This code is already in use.')
    items.push(value)
  }
}

function findDomain(state: State, code: string) {
  return required(
    state.domains.find((domain) => domain.code === code),
    'Domain',
  )
}

function findRound(state: State, number: number) {
  return required(
    state.rounds.find((round) => round.number === number),
    'Round',
  )
}

export const demoApi: Api = {
  async login() {
    return { id: 'demo', name: 'Demo Admin', email: 'admin@example.com' }
  },
  async config() {
    const { published_rounds, ...flags } = read().settings
    return { current_cycle: cycle, flags, published_rounds }
  },
  async counts() {
    return { students: 1248, admins: 12 }
  },
  async domains() {
    return read().domains
  },
  async rounds() {
    return read().rounds
  },
  async questions(round, subdomain) {
    const { domains, questions } = read()
    const codes = new Set(domains.flatMap((domain) => domain.subdomains.map((sub) => sub.code)))
    return questions.filter(
      (q) =>
        (round === undefined || q.round_number === round) &&
        (subdomain ? q.subdomain_code === subdomain : codes.has(q.subdomain_code)),
    )
  },

  async saveDomain(value, editing) {
    const state = read()
    saveItem(state.domains, { ...value, subdomains: [] }, editing)
    write(state)
  },
  async deleteDomain(code) {
    const state = read()
    const item = findDomain(state, code)
    if (item.subdomains.length) throw new ApiError(409, 'Remove the subdomains first.')
    state.domains = state.domains.filter((domain) => domain !== item)
    write(state)
  },
  async saveSubdomain(parent, value, editing) {
    const state = read()
    saveItem(findDomain(state, parent).subdomains, { ...value, domain_code: parent }, editing)
    write(state)
  },
  async deleteSubdomain(parent, code) {
    const state = read()
    const domain = findDomain(state, parent)
    const item = required(
      domain.subdomains.find((sub) => sub.code === code),
      'Subdomain',
    )
    domain.subdomains = domain.subdomains.filter((sub) => sub !== item)
    write(state)
  },

  async createRound(number) {
    const state = read()
    if (!Number.isInteger(number) || number < 1 || number > 99)
      throw new ApiError(422, 'Use a whole number from 1 to 99.')
    if (state.rounds.some((round) => round.number === number))
      throw new ApiError(409, 'Round already exists.')
    state.rounds.push({ number, cycle, status: 'draft' })
    state.rounds.sort((a, b) => a.number - b.number)
    write(state)
  },
  async updateRound(number, status) {
    const state = read()
    const round = findRound(state, number)
    if (status === round.status) return
    if (status !== (round.status === 'active' ? 'closed' : 'active'))
      throw new ApiError(409, 'Invalid status change.')
    if (status === 'active' && state.rounds.some((item) => item.status === 'active')) {
      throw new ApiError(409, 'Close the active round before starting another one.')
    }
    round.status = status
    write(state)
  },
  async deleteRound(number) {
    const state = read()
    const round = findRound(state, number)
    if (round.status !== 'draft') throw new ApiError(409, 'Only drafts can be deleted.')
    if (state.questions.some((q) => q.round_number === number))
      throw new ApiError(409, 'Remove the questions first.')
    state.rounds = state.rounds.filter((item) => item !== round)
    write(state)
  },

  async saveQuestion({ round, subdomain, ...fields }, id) {
    const state = read()
    findRound(state, round)
    const subs = state.domains.flatMap((item) => item.subdomains)
    required(
      subs.find((item) => item.code === subdomain),
      'Subdomain',
    )
    const { question, timed, time_seconds, type, options, correct } = fields
    if (!question.trim()) throw new ApiError(422, 'Enter the question text.')
    if (
      timed ? !Number.isInteger(time_seconds) || !time_seconds || time_seconds < 1 : time_seconds !== null
    ) {
      throw new ApiError(422, 'Enter a positive whole number of seconds or turn the timer off.')
    }
    if (type === 'mcq') {
      if (!options || Object.keys(options).length < 2 || !correct || !Object.hasOwn(options, correct)) {
        throw new ApiError(422, 'Add at least two options and select the correct answer.')
      }
    } else if (options || correct) throw new ApiError(422, 'Subjective questions have no answer options.')
    if (id) {
      const existing = state.questions.find(
        (q) => q.id === id && q.round_number === round && q.subdomain_code === subdomain,
      )
      Object.assign(required(existing, 'Question'), fields)
    } else {
      state.questions.push({
        ...fields,
        id: crypto.randomUUID(),
        cycle,
        round_number: round,
        subdomain_code: subdomain,
      })
    }
    write(state)
  },
  async deleteQuestion({ id, round_number, subdomain_code }) {
    const state = read()
    if (findRound(state, round_number).status !== 'draft')
      throw new ApiError(409, 'Only draft rounds allow deletion.')
    const question = state.questions.find(
      (q) => q.id === id && q.round_number === round_number && q.subdomain_code === subdomain_code,
    )
    required(question, 'Question')
    state.questions = state.questions.filter((q) => q !== question)
    write(state)
  },

  async results(round) {
    const state = read()
    findRound(state, round)
    return state.results.filter((r) => r.round_number === round).sort((a, b) => b.score - a.score)
  },
  async userResults(round, userId) {
    const state = read()
    findRound(state, round)
    if (!state.results.some((r) => r.user_id === userId) && !sampleApplications.some((a) => a.user_id === userId))
      throw new ApiError(404, 'User not found.')
    return state.results.filter((r) => r.round_number === round && r.user_id === userId).sort((a, b) => b.score - a.score)
  },
  async saveResult(round, applicationId, userId, score) {
    const state = read()
    if (findRound(state, round).status !== 'closed') throw new ApiError(409, 'Close the round first.')
    if (!Number.isFinite(score) || score < 0 || score > 9999.9)
      throw new ApiError(422, 'Enter a score from 0 to 9999.9.')
    const result = state.results.find((r) => r.round_number === round && r.application_id === applicationId)
    const application = result ?? state.results.find((r) => r.application_id === applicationId) ??
      sampleApplications.find((a) => a.application_id === applicationId)
    if (!application || application.user_id !== userId) throw new ApiError(404, 'Application not found.')
    if (result) {
      result.score = score
      result.status = 'pending'
    } else {
      state.results.push({ cycle, round_number: round, application_id: applicationId, user_id: userId,
        subdomain_code: application.subdomain_code, score, status: 'pending' })
    }
    write(state)
  },
  async applyCutoff(round, subdomain, cutoff) {
    const state = read()
    if (findRound(state, round).status !== 'closed') throw new ApiError(409, 'Close the round first.')
    if (!state.domains.some((d) => d.subdomains.some((s) => s.code === subdomain)))
      throw new ApiError(404, 'Subdomain not found.')
    if (!Number.isFinite(cutoff) || cutoff < 0 || cutoff > 9999.9)
      throw new ApiError(422, 'Enter a cutoff from 0 to 9999.9.')
    let qualified = 0
    let disqualified = 0
    for (const result of state.results) {
      if (result.round_number !== round || result.subdomain_code !== subdomain) continue
      if (result.score >= cutoff) { result.status = 'qualified'; qualified++ }
      else { result.status = 'disqualified'; disqualified++ }
    }
    write(state)
    return { round_number: round, subdomain, cutoff, qualified, disqualified, skipped: 0 }
  },
  async settings() {
    return read().settings
  },
  async saveSettings(settings) {
    const state = read()
    const next = { ...state.settings, ...settings }
    if (settings.published_rounds?.some((n) => findRound(state, n).status !== 'closed'))
      throw new ApiError(409, 'Only closed rounds can be published.')
    state.settings = next
    write(state)
    return next
  },
}
