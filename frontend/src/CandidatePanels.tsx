import { useEffect, useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUpRight, Pencil, Trash2 } from 'lucide-react'
import { useAction, useApi, useCatalog, useSession } from './portal'
import { Album, Confirm, Drawer, Modal, roundName } from './ui'
import type { Decision, Review, Student, StudentInput } from './types'

export const decisionLabels = { in_progress: 'In progress', accepted: 'Accepted', rejected: 'Rejected' }
type Panel = { id: string; close: () => void }

function Load({ query }: { query: { error: Error | null; refetch: () => Promise<unknown> } }) {
  return query.error ? <div role="alert" className="form-stack">{query.error.message}
    <button className="btn" onClick={() => void query.refetch()}>Retry</button></div> : <p role="status">Loading…</p>
}

export function StudentForm({ student, close, saved }: {
  student?: Student; close: () => void; saved: (id: string) => void
}) {
  const { api, demo } = useSession()
  const client = useQueryClient()
  const action = useAction()
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const value = (key: string) => String(form.get(key) ?? '').trim()
    const fields: StudentInput = { name: value('name'), email: value('email'),
      reg_no: value('reg_no').toUpperCase(), mobile_no: value('mobile_no') }
    const changes = Object.fromEntries(Object.entries(fields).filter(([k,v]) =>
      v && v !== student?.[k as keyof StudentInput]))
    if (!Object.keys(changes).length) return close()
    let id = ''
    if (await action.run(async () => {
      id = (await api.saveStudent(changes, student?.id)).id
      if (!student) await client.invalidateQueries({queryKey: ['account-counts']})
    }, student ? 'Profile updated' : 'Student added')) saved(id)
  }
  return <Modal title={student ? 'Edit student' : 'Add student'} onClose={() => !action.pending && close()}>
    <form className="form-stack" onSubmit={submit}>
      {demo && <p className="page-hint">Use sample details only. Demo changes are saved in this browser.</p>}
      <label className="field">Full name<input required name="name" maxLength={255} pattern=".*\S.*" defaultValue={student?.name}/></label>
      <label className="field">Registration number<input required name="reg_no" pattern="[0-9]{2}[a-zA-Z]{3}[0-9]{4}" placeholder="25BCE1234" defaultValue={student?.reg_no}/></label>
      <label className="field">Email<input name="email" required type="email" defaultValue={student?.email}/></label>
      <label className="field">Mobile number<input name="mobile_no" type="tel" pattern="(\+91)?[0-9]{10}" required={!student || !!student.mobile_no}
        placeholder="10 digits, optional +91" defaultValue={student?.mobile_no ?? ''}/></label>
      {action.error && <p role="alert" className="error">{action.error}</p>}
      <div className="form-actions"><button type="button" className="btn" disabled={action.pending} onClick={close}>Cancel</button>
        <button className="btn primary" disabled={action.pending}>{student ? 'Save profile' : 'Add student'}</button></div>
    </form>
  </Modal>
}

export function ProfilePanel({id, close, open}: Panel & {open: (id: string) => void}) {
  const api = useApi()
  const client = useQueryClient()
  const {config} = useCatalog()
  const query = useQuery({queryKey: ['candidate', config.current_cycle, id], queryFn: () => api.candidate(id)})
  const [mode, setMode] = useState<'edit' | 'delete'>()
  const action = useAction()
  const data = query.data
  const user = data?.user
  async function remove() {
    await action.run(async () => {
      await api.deleteStudent(id)
      close()
      client.removeQueries({queryKey: ['candidate', config.current_cycle, id], exact: true})
      await client.invalidateQueries({queryKey: ['account-counts']})
    }, 'Student deleted')
  }
  return <Drawer title="Student profile" onClose={close}>
    {!data ? <Load query={query}/> : <div className="form-stack candidate-detail">
      <h2>{user?.name || 'Name unavailable'}</h2>
      <dl><dt>Student ID</dt><dd>{id}</dd>
        <dt>Registration</dt><dd>{user?.reg_no || '—'}</dd><dt>Email</dt><dd>{user?.email || '—'}</dd>
        <dt>Mobile</dt><dd>{user?.mobile_no || '—'}</dd></dl>
      {user && <div className="candidate-actions">
        <button className="btn" onClick={() => setMode('edit')}><Pencil size={16}/> Edit profile</button>
        {!data.applications.length && <button className="btn" onClick={() => setMode('delete')}><Trash2 size={16}/> Delete student</button>}
      </div>}
      <h3>Applications · {data.cycle}</h3>
      {!data.applications.length && <p>No applications this cycle.</p>}
      {data.applications.map(a => <button className="track-link" key={a.id} onClick={() => open(a.id)}>
        <span>{a.domain_code} / {a.subdomain_code}<small>{a.id}</small></span>
        <span className={'decision ' + a.status}>{decisionLabels[a.status]}</span><ArrowUpRight size={16}/>
      </button>)}
      {mode === 'edit' && user && <StudentForm student={user} close={() => setMode(undefined)} saved={() => setMode(undefined)}/>}
      {mode === 'delete' && <Confirm title="Delete student?" description={'Permanently remove the profile for ' + user?.name + '?'}
        pending={action.pending} error={action.error} onClose={() => {action.clear(); setMode(undefined)}} onConfirm={remove}/>}
    </div>}
  </Drawer>
}

export function ApplicationPanel({id, close, review}: Panel & {review: (id: string, n: number) => void}) {
  const api = useApi()
  const {config} = useCatalog()
  const action = useAction()
  const query = useQuery({queryKey: ['application', config.current_cycle, id], queryFn: () => api.application(id)})
  const data = query.data
  const [change, setChange] = useState<{from: Decision; to: Decision}>()
  return <Drawer title="Application" onClose={close}>
    {!data ? <Load query={query}/> : <div className="form-stack candidate-detail">
      <div><h2>{data.user?.name ?? data.user_id}</h2><small>{id} · {data.domain_code} / {data.subdomain_code}</small></div>
      <h3>Final decision</h3>
      <p>Round scores and cutoffs are separate from this decision.</p>
      <div className="candidate-actions">{(Object.keys(decisionLabels) as Decision[]).map(status =>
        <button className={'btn' + (status === data.status ? ' primary' : '')} aria-pressed={status === data.status}
          key={status} disabled={status === data.status} onClick={() => setChange({from: data.status, to: status})}>
          {decisionLabels[status]}</button>)}</div>
      <h3>Round history</h3>
      {!data.rounds.length && <p>No rounds configured.</p>}
      {data.rounds.map(r => <button className="track-link" key={r.number} onClick={() => review(id, r.number)}>
        <Album number={r.number}/><span>{roundName(r.number)} · {r.status}
          <small>{r.result ? 'Score ' + r.result.score + ' · ' + r.result.status : r.attempt ? 'Attempt started' : 'No attempt'}</small>
        </span><ArrowUpRight size={18}/>
      </button>)}
      {change && <Confirm title="Change final decision?" confirmLabel="Confirm decision" pending={action.pending}
        description={id + ' · ' + (data.user?.name || data.user_id) + ' — ' + decisionLabels[change.from] + ' → ' + decisionLabels[change.to]}
        error={action.error} onClose={() => {action.clear(); setChange(undefined)}} onConfirm={async () => {
          if (await action.run(() => api.decide(id, change.to, change.from), 'Decision updated')) setChange(undefined)
        }}/>}
    </div>}
  </Drawer>
}

export function ReviewPanel({id, number, close, next}: Panel & {number: number; next?: () => void}) {
  const api = useApi()
  const {config} = useCatalog()
  const query = useQuery({queryKey: ['review', config.current_cycle, id, number], queryFn: () => api.review(id, number), staleTime: 0})
  const [draft, setDraft] = useState<string>()
  const [confirm, setConfirm] = useState<'discard' | 'reset'>()
  const action = useAction()
  const row = query.data
  const dirty = draft !== undefined && draft !== String(row?.result?.score ?? '')
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  function dismiss() {
    if (!action.pending) dirty ? setConfirm('discard') : close()
  }
  async function save(r: Review) {
    if (draft === undefined || !draft || !dirty || !r.can_score) return
    if (await action.run(() => api.saveResult(number, id, r.user_id, Number(draft)), 'Score saved')) {
      setDraft(undefined)
      if (next) next()
      else close()
    }
  }
  return <Drawer title={'Review · ' + roundName(number)} onClose={dismiss}>
    {!row ? <Load query={query}/> : <div className="form-stack candidate-detail">
      <div><h2>{row.user?.name || row.user_id}</h2><small>{row.id} · {row.subdomain_code} · {row.round_status}</small></div>
      <h3>Answers ({row.responses.length}{row.attempt ? ' of ' + row.attempt.question_ids.length : ''})</h3>
      {row.responses.length === 0 && <p>No answers submitted.</p>}
      {row.responses.map(({id: key, question, response}, i) => {
        const answer = (text: string) => question?.options?.[text] ? text + ' · ' + question.options[text] : text
        return <article className="answer" key={key}>
          <strong>{i + 1}. {question?.question || 'Question unavailable · ' + key}</strong>
          <small>Submitted answer</small><p>{answer(response)}</p>
          {question?.correct && <><small>Correct answer</small><p>{answer(question.correct)}</p></>}
        </article>
      })}
      {row.result && <p>Saved score <strong>{row.result.score}</strong> · {row.result.status}
        {row.result.cutoff != null && ' · Cutoff ' + row.result.cutoff}</p>}
      {row.can_score ? <form className="form-stack" onSubmit={e => {e.preventDefault(); void save(row)}}>
        <label className="field">Score<input type="number" min="0" max="9999.9" step="any" required
          value={draft ?? row.result?.score ?? ''} onChange={e => setDraft(e.target.value)}/></label>
        {row.result && <p>Changing the score resets qualification to pending.</p>}
        {action.error && <p role="alert" className="error">{action.error}</p>}
        <button className="btn primary" disabled={!dirty || action.pending || !draft}>{next ? 'Save and next' : 'Save score'}</button>
      </form> : <p className="settings-notice">{row.published ? 'Published results are locked.' :
        row.round_status === 'closed' ? 'Scoring is paused while a cutoff is in progress.' : 'Scoring opens after the round closes.'}</p>}
      {number === 1 && row.round_status === 'active' && !row.published && row.attempt && !row.result &&
        <button className="btn" onClick={() => setConfirm('reset')}>Reset quiz</button>}
      {confirm === 'discard' && <Confirm title="Discard unsaved score?" description="Your changes will be lost."
        confirmLabel="Discard" pending={false} onClose={() => setConfirm(undefined)} onConfirm={close}/>}
      {confirm === 'reset' && <Confirm title="Reset quiz?" description={'Delete the timer, assignment and all answers for ' + id + ' so the student can retry Round 01?'}
        confirmLabel="Reset attempt" pending={action.pending} error={action.error} onClose={() => {action.clear(); setConfirm(undefined)}}
        onConfirm={async () => {if (await action.run(() => api.resetQuiz(id), 'Attempt reset')) close()}}/>}
    </div>}
  </Drawer>
}
