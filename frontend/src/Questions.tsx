import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Check, Clock3, Eye, Pencil, Plus, Search, Trash2, X } from 'lucide-react'
import { useAction, useApi, useCatalog, useIsGod, useQuestions } from './portal'
import type { Question, QuestionInput } from './types'
import { Confirm, Drawer, PageHeading } from './ui'
import './questions.css'

const types = { mcq: 'MCQ', subjective: 'Subjective' }
type Selection = { mode: 'preview' | 'edit' | 'delete'; question: Question }

export default function Questions() {
  const api = useApi()
  const { rounds, domains } = useCatalog()
  const action = useAction()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const [selection, select] = useState<Selection | null>(null)
  const creating = params.get('new') === '1'
  const round = rounds.find((r) => r.number === Number(params.get('round')))
  const domain = domains.find((d) => d.code === params.get('domain'))
  const allSubs = domains.flatMap((d) => d.subdomains)
  const subs = domain?.subdomains ?? allSubs
  const sub = subs.find((s) => s.code === params.get('subdomain'))
  const names = new Map(allSubs.map((s) => [s.code, s.name]))
  const typeFilter = params.get('type')
  const type = typeFilter === 'mcq' || typeFilter === 'subjective' ? typeFilter : ''
  const query = useQuestions(round?.number, sub?.code)
  const needle = search.trim().toLowerCase()
  const items = (query.data ?? [])
    .filter(
      (q) =>
        (!domain || subs.some((s) => s.code === q.subdomain_code)) &&
        (!type || q.type === type) &&
        q.question.toLowerCase().includes(needle),
    )
    .sort((a, b) => a.round_number - b.round_number)
  const filtered = Boolean(round || domain || sub || type || needle)

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace: true })
  }

  function close() {
    select(null)
    action.clear()
    if (creating) update({ new: '' })
  }

  function saved(input: QuestionInput) {
    setSearch('')
    select(null)
    update({
      new: '',
      round: String(input.round),
      subdomain: input.subdomain,
      domain: allSubs.find((s) => s.code === input.subdomain)?.domain_code ?? '',
      type: '',
    })
  }

  return (
    <>
      <PageHeading title="Question bank">
        <button className="btn primary" onClick={() => update({ new: '1' })}>
          <Plus size={18} /> Add question
        </button>
      </PageHeading>
      <section className="panel qb-panel" aria-label="Questions">
        <div className="qb-filters">
          <label className="field qb-search">
            <Search size={17} aria-hidden />
            <input
              type="search"
              aria-label="Search questions"
              placeholder="Search questions"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <label className="field">
            <select
              aria-label="Filter by round"
              value={round?.number ?? ''}
              onChange={(e) => update({ round: e.target.value })}
            >
              <option value="">All rounds</option>
              {rounds.map((r) => (
                <option key={r.number} value={r.number}>
                  Round {r.number}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <select
              aria-label="Filter by domain"
              value={domain?.code ?? ''}
              onChange={(e) => update({ domain: e.target.value, subdomain: '' })}
            >
              <option value="">All domains</option>
              {domains.map((d) => (
                <option key={d.code} value={d.code}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <select
              aria-label="Filter by subdomain"
              value={sub?.code ?? ''}
              onChange={(e) => update({ subdomain: e.target.value })}
            >
              <option value="">All subdomains</option>
              {subs.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <select
              aria-label="Filter by type"
              value={type}
              onChange={(e) => update({ type: e.target.value })}
            >
              <option value="">All types</option>
              <option value="mcq">MCQ</option>
              <option value="subjective">Subjective</option>
            </select>
          </label>
        </div>
        <div className="qb-summary">
          <span role="status">
            {query.isPending
              ? 'Loading questions…'
              : query.isError
                ? 'Questions unavailable'
                : `${items.length} question${items.length === 1 ? '' : 's'}`}
          </span>
          {filtered && (
            <button
              onClick={() => {
                setSearch('')
                setParams({}, { replace: true })
              }}
            >
              Clear filters
            </button>
          )}
        </div>
        {query.isError ? (
          <div className="empty" role="alert">
            <p>{query.error.message}</p>
            <button className="btn" onClick={() => query.refetch()}>
              Retry
            </button>
          </div>
        ) : (
          query.isSuccess &&
          !items.length && (
            <div className="empty">
              {filtered
                ? 'No matching questions. Try another filter.'
                : 'No questions yet. Add your first question above.'}
            </div>
          )
        )}
        {!query.isError &&
          items.map((q, i) => {
            const draft = rounds.some((r) => r.number === q.round_number && r.status === 'draft')
            return (
              <article className="qb-row" key={JSON.stringify([q.round_number, q.subdomain_code, q.id])}>
                <button
                  className="qb-preview"
                  title="Preview question"
                  onClick={() => select({ mode: 'preview', question: q })}
                >
                  <span className="qb-index">{String(i + 1).padStart(2, '0')}</span>
                  <span className="qb-item">
                    <span className="qb-title">{q.question}</span>
                    <Metadata q={q} name={names.get(q.subdomain_code)} />
                  </span>
                </button>
                <div className="qb-tools">
                  <button
                    className="icon-btn qb-view"
                    title="Preview question"
                    aria-label={`Preview question ${i + 1}`}
                    onClick={() => select({ mode: 'preview', question: q })}
                  >
                    <Eye size={17} />
                  </button>
                  <button
                    className="icon-btn"
                    title="Edit question"
                    aria-label={`Edit question ${i + 1}`}
                    onClick={() => select({ mode: 'edit', question: q })}
                  >
                    <Pencil size={16} />
                  </button>
                  <button
                    className="icon-btn"
                    disabled={!draft}
                    aria-label={`Delete question ${i + 1}`}
                    title={draft ? 'Delete question' : 'Only draft rounds allow deletion'}
                    onClick={() => select({ mode: 'delete', question: q })}
                  >
                    <Trash2 size={17} />
                  </button>
                </div>
              </article>
            )
          })}
      </section>

      {(creating || selection?.mode === 'edit') && (
        <QuestionEditor
          initialRound={round?.number}
          initialDomain={domain?.code ?? sub?.domain_code}
          initialSub={sub?.code}
          question={selection?.question}
          close={close}
          saved={saved}
        />
      )}
      {selection?.mode === 'preview' && (
        <QuestionPreview
          q={selection.question}
          name={names.get(selection.question.subdomain_code)}
          close={close}
          edit={() => select({ ...selection, mode: 'edit' })}
        />
      )}
      {selection?.mode === 'delete' && (
        <Confirm
          title="Delete question?"
          description={`This permanently removes “${selection.question.question}” from Round ${selection.question.round_number}.`}
          confirmLabel="Delete question"
          onClose={close}
          pending={action.pending}
          error={action.error}
          onConfirm={async () => {
            if (await action.run(() => api.deleteQuestion(selection.question), 'Question deleted')) close()
          }}
        />
      )}
    </>
  )
}

function Metadata({ q, name }: { q: Question; name?: string }) {
  return (
    <span className="qb-meta">
      <span className={`qb-type ${q.type}`}>{types[q.type]}</span>
      <span>Round {q.round_number}</span> · <span>{name ?? q.subdomain_code}</span> ·
      <span className="qb-duration">
        <Clock3 size={13} /> {q.timed ? `${q.time_seconds}s` : 'Untimed'}
      </span>
    </span>
  )
}

function QuestionPreview({
  q,
  name,
  close,
  edit,
}: {
  q: Question
  name?: string
  close: () => void
  edit: () => void
}) {
  return (
    <Drawer title="Question preview" onClose={close}>
      <div className="form-stack">
        <Metadata q={q} name={name} />
        <p className="qb-prompt">{q.question}</p>
        {q.options && (
          <div className="qb-answers">
            {Object.entries(q.options).map(([key, value]) => (
              <div key={key} className={q.correct === key ? 'qb-correct' : ''}>
                <b>{key}</b>
                <span>{value}</span>
                {q.correct === key && <Check size={18} aria-label="Correct answer" />}
              </div>
            ))}
          </div>
        )}
        <div className="form-actions">
          <button className="btn" onClick={close}>
            Close
          </button>
          <button className="btn primary" onClick={edit}>
            <Pencil size={16} />
            Edit question
          </button>
        </div>
      </div>
    </Drawer>
  )
}

interface EditorProps {
  question?: Question
  initialRound?: number
  initialDomain?: string
  initialSub?: string
  close: () => void
  saved: (input: QuestionInput) => void
}

function QuestionEditor({ question: q, initialRound, initialDomain, initialSub, close, saved }: EditorProps) {
  const isGod = useIsGod()
  const { rounds, domains } = useCatalog()
  const api = useApi()
  const action = useAction()
  const [round, setRound] = useState(
    q?.round_number ?? initialRound ?? rounds.find((r) => r.status === 'draft')?.number ?? 0,
  )
  const [domain, setDomain] = useState(
    domains.find((d) => d.subdomains.some((s) => s.code === q?.subdomain_code))?.code ?? initialDomain ?? '',
  )
  const [sub, setSub] = useState(q?.subdomain_code ?? initialSub ?? '')
  const [type, setType] = useState(q?.type ?? 'mcq')
  const [options, setOptions] = useState(() => Object.entries(q?.options ?? { a: '', b: '' }))
  const [correct, setCorrect] = useState(q?.correct ?? '')
  const [timed, setTimed] = useState(q?.timed ?? false)
  const [error, setError] = useState('')
  const subs = domains.find((d) => d.code === domain)?.subdomains ?? []
  const mcq = type === 'mcq'
  const needsRound = !rounds.length
  const needsSub = !domains.some((d) => d.subdomains.length)

  function addOption() {
    // Existing keys must stay stable when options are added or removed.
    let n = 0
    let key: string
    do {
      key = n < 26 ? String.fromCharCode(97 + n) : `option${n + 1}`
      n++
    } while (options.some(([k]) => k.toLowerCase() === key))
    setOptions([...options, [key, '']])
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const question = String(form.get('question') ?? '').trim()
    if (!question) return setError('Enter a question.')
    if (mcq && options.some(([, text]) => !text.trim())) return setError('Enter text for every option.')
    if (mcq && !correct) return setError('Select the correct answer.')
    setError('')
    const input: QuestionInput = {
      round,
      subdomain: sub,
      question,
      type,
      timed,
      time_seconds: timed ? Number(form.get('seconds')) : null,
      options: mcq ? Object.fromEntries(options.map(([key, text]) => [key, text.trim()])) : null,
      correct: mcq ? correct : null,
    }
    if (await action.run(() => api.saveQuestion(input, q?.id), q ? 'Question updated' : 'Question added'))
      saved(input)
  }

  return (
    <Drawer
      title={q ? 'Edit question' : 'Add question'}
      onClose={() => {
        if (!action.pending) close()
      }}
    >
      {!q && (needsRound || needsSub) ? (
        <div className="form-stack">
          <p>
            {!isGod ? 'Ask a super admin to set up a round and subdomain before adding questions.' : needsRound
              ? 'Create a round before adding questions.'
              : 'Add a subdomain before adding questions.'}
          </p>
          <Link className="btn primary" to={needsRound ? '/rounds' : '/domains'}>
            {isGod ? 'Manage' : 'View'} {needsRound ? 'rounds' : 'domains'}
          </Link>
        </div>
      ) : (
        <form className="form-stack" onSubmit={submit}>
          {q ? (
            <div className="qb-meta">
              <b>Round {round}</b> · {subs.find((s) => s.code === sub)?.name ?? sub}
            </div>
          ) : (
            <>
              <label className="field">
                Round
                <select required value={round || ''} onChange={(e) => setRound(Number(e.target.value))}>
                  <option value="">Choose round</option>
                  {rounds.map((r) => (
                    <option key={r.number} value={r.number}>
                      Round {r.number} ({r.status})
                    </option>
                  ))}
                </select>
              </label>
              <div className="qb-pair">
                <label className="field">
                  Domain
                  <select
                    required
                    value={domain}
                    onChange={(e) => {
                      setDomain(e.target.value)
                      setSub('')
                    }}
                  >
                    <option value="">Choose domain</option>
                    {domains.map((d) => (
                      <option key={d.code} value={d.code} disabled={!d.subdomains.length}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Subdomain
                  <select required disabled={!domain} value={sub} onChange={(e) => setSub(e.target.value)}>
                    <option value="">Choose subdomain</option>
                    {subs.map((s) => (
                      <option key={s.code} value={s.code}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </>
          )}
          <label className="field">
            Question type
            <select value={type} onChange={(e) => setType(e.target.value as Question['type'])}>
              <option value="mcq">Multiple choice (MCQ)</option>
              <option value="subjective">Subjective</option>
            </select>
          </label>
          <label className="field">
            Question
            <textarea
              required
              rows={3}
              name="question"
              placeholder="Enter your question"
              defaultValue={q?.question}
            />
          </label>
          {mcq && (
            <fieldset className="qb-options">
              <legend>Answer options</legend>
              <p>Select the correct option. A match earns 1 mark. Incorrect or skipped answers earn 0.</p>
              {options.map(([key, text], index) => (
                <div key={key} className="qb-option">
                  <input
                    type="radio"
                    required
                    name="correct"
                    checked={correct === key}
                    aria-label={`Mark option ${key} correct`}
                    onChange={() => setCorrect(key)}
                  />
                  <label className="field">
                    <input
                      required
                      value={text}
                      placeholder={`Option ${key.toUpperCase()}`}
                      aria-label={`Option ${key}`}
                      onChange={(e) =>
                        setOptions(options.map((pair, i) => (i === index ? [key, e.target.value] : pair)))
                      }
                    />
                  </label>
                  <button
                    type="button"
                    className="icon-btn"
                    disabled={options.length <= 2}
                    aria-label={`Remove option ${key}`}
                    onClick={() => {
                      setOptions(options.filter(([k]) => k !== key))
                      if (key === correct) setCorrect('')
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
              <button type="button" className="btn" onClick={addOption}>
                <Plus size={16} />
                Add option
              </button>
            </fieldset>
          )}
          <label className="qb-timer">
            <input type="checkbox" checked={timed} onChange={(e) => setTimed(e.target.checked)} /> Set a time
            limit
          </label>
          {timed && (
            <label className="field">
              Time limit (seconds)
              <input
                type="number"
                min="1"
                step="1"
                required
                name="seconds"
                defaultValue={q?.time_seconds ?? 30}
              />
            </label>
          )}
          {(error || action.error) && (
            <div className="error" role="alert">
              {error || action.error}
            </div>
          )}
          <div className="form-actions">
            <button type="button" className="btn" onClick={close} disabled={action.pending}>
              Cancel
            </button>
            <button type="submit" className="btn primary" disabled={action.pending}>
              {action.pending ? 'Saving…' : q ? 'Save changes' : 'Save question'}
            </button>
          </div>
        </form>
      )}
    </Drawer>
  )
}
