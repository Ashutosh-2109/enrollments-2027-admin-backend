import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { BookOpen, Plus, Trash2 } from 'lucide-react'
import { Album, roundName, Confirm, Modal, PageHeading, RoundBadge } from './ui'
import { useAction, useApi, useCatalog, useIsGod, useQuestions, useSettings } from './portal'
import type { Round } from './types'

export default function Rounds() {
  const isGod = useIsGod()
  const { rounds, config } = useCatalog()
  const settings = useSettings()
  const api = useApi()
  const questions = useQuestions()
  const [params, setParams] = useSearchParams()
  const { pending, error, clear, run } = useAction()
  const [confirm, setConfirm] = useState<{
    round: Round
    action: 'Activate' | 'Close' | 'Reopen' | 'Delete'
  }>()
  const selected = Number(params.get('round'))
  useEffect(() => {
    if (!selected) return
    const frame = requestAnimationFrame(() =>
      document.getElementById('round-' + selected)?.scrollIntoView({ block: 'nearest' }),
    )
    return () => cancelAnimationFrame(frame)
  }, [selected])
  const active = rounds.find((r) => r.status === 'active')
  const numbers = rounds.map((r) => r.number)
  const next = Math.max(0, ...numbers) + 1
  function close() {
    if (pending) return
    if (params.has('new')) setParams({}, { replace: true })
    setConfirm(undefined)
    clear()
  }
  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const number = Number(new FormData(e.currentTarget).get('number'))
    if (await run(() => api.createRound(number), roundName(number) + ' created')) {
      setParams({ round: String(number) }, { replace: true })
    }
  }
  const counts = (n: number) => questions.data?.filter((q) => q.round_number === n).length
  function details(r: Round) {
    const count = counts(r.number)
    const verb = r.status === 'draft' ? 'Activate' : r.status === 'active' ? 'Close' : 'Reopen'
    const published = settings.data?.published_rounds.includes(r.number)
    const blocked = r.grading_in_progress ? 'Finish MCQ grading in Evaluation first'
      : published ? 'Unpublish results in Settings first'
      : active && active.number !== r.number ? 'Close the active round first'
      : r.status === 'closed' && (!settings.isSuccess || settings.data.current_cycle !== config.current_cycle)
        ? 'Check publication settings before reopening' : undefined
    return (
      <article
        id={'round-' + r.number}
        className={'panel round-item ' + (selected === r.number ? 'selected' : '')}
        key={r.number}
      >
        <div className="round-summary">
          <Album number={r.number} />
          <div>
            <h2>{roundName(r.number)}</h2>
            <span>
              {count ?? '—'} question{count === 1 ? '' : 's'}
            </span>
          </div>
          <RoundBadge status={r.status} />
          {r.grading_in_progress && (isGod ? <Link to={'/candidates/evaluation?round=' + r.number}>Finish grading</Link> : <small>Grading in progress</small>)}
        </div>
        <div className="round-actions">
          <Link className="btn" to={'/questions?round=' + r.number}>
            <BookOpen size={17} />
            Questions
          </Link>
          {isGod && <button
            className="btn primary"
            onClick={() => setConfirm({ round: r, action: verb })}
            title={blocked}
            disabled={!!blocked}
          >
            {verb}
          </button>}
          {isGod && r.status === 'draft' && (
            <button
              className="icon-btn"
              aria-label={'Delete ' + roundName(r.number)}
              onClick={() => setConfirm({ round: r, action: 'Delete' })}
            >
              <Trash2 />
            </button>
          )}
        </div>
      </article>
    )
  }
  const action = confirm?.action
  const deleting = action === 'Delete'
  const closing = action === 'Close'
  async function change() {
    if (!confirm) return
    const number = confirm.round.number
    if (
      await run(
        () => (deleting ? api.deleteRound(number) : api.updateRound(number, closing ? 'closed' : 'active')),
        roundName(number) + (deleting ? ' deleted' : closing ? ' closed' : ' activated'),
      )
    ) {
      setConfirm(undefined)
      if (deleting && number === selected) setParams({}, { replace: true })
    }
  }
  return (
    <>
      <PageHeading title="Rounds">
        {isGod ? <button className="btn primary" onClick={() => setParams({ new: '1' })}>
          <Plus size={18} />
          Create round
        </button> : <span className="read-only">Read only</span>}
      </PageHeading>
      {isGod && rounds.length > 0 && (
        <p className="page-hint">
          {active
            ? 'Close ' + roundName(active.number) + ' before activating another round.'
            : 'Only one round can be active at a time.'}{' '}
          Only empty drafts can be deleted.
        </p>
      )}
      {questions.isError && (
        <div className="load-error">
          Question counts unavailable.{' '}
          <button className="btn" onClick={() => void questions.refetch()}>
            Retry
          </button>
        </div>
      )}
      {settings.isError && <div role="alert" className="load-error">
        Publication status unavailable.{' '}
        <button className="btn" onClick={() => void settings.refetch()}>Retry</button>
      </div>}
      <div className="round-list">{rounds.map(details)}</div>
      {!rounds.length && (
        <div className="panel empty">No rounds yet.</div>
      )}
      {isGod && params.get('new') === '1' && (
        <Modal title="Create round" onClose={close}>
          <form className="form-stack" onSubmit={create}>
            <label className="field">
              Round number
              <input
                name="number"
                type="number"
                min={1}
                max={99}
                required
                defaultValue={next <= 99 ? next : undefined}
              />
            </label>
            <p>The new round will start as a draft. Add questions before activating it.</p>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <div className="form-actions">
              <button type="button" className="btn" onClick={close}>
                Cancel
              </button>
              <button className="btn primary" disabled={pending}>
                Create round
              </button>
            </div>
          </form>
        </Modal>
      )}
      {isGod && confirm && (
        <Confirm
          title={action + ' ' + roundName(confirm.round.number) + '?'}
          confirmLabel={action + ' round'}
          description={
            deleting
              ? 'This removes the draft permanently. Delete its questions first.'
              : closing
                ? 'Submissions will stop. MCQ-only attempts are scored automatically at 1 mark per correct answer. Written answers still need review.'
                : (counts(confirm.round.number) === 0 ? 'This round has no questions yet. ' : '') +
                  'Candidates can start once the round is active. You cannot return it to draft.'
          }
          pending={pending}
          error={error}
          onClose={close}
          onConfirm={change}
        />
      )}
    </>
  )
}
