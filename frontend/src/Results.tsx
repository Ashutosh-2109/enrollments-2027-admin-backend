import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { SlidersHorizontal, Pencil, Plus, Trophy } from 'lucide-react'
import { useAction, useApi, useCatalog, useSession } from './portal'
import { Modal, PageHeading, roundName } from './ui'
import type { CutoffResult, RoundResult } from './types'
import './results-settings.css'

export default function Results() {
  const { rounds, domains, config } = useCatalog()
  const api = useApi()
  const [round, setRound] = useState(rounds.find((r) => r.status === 'closed')?.number ?? rounds[0]?.number ?? 0)
  const [subdomain, setSubdomain] = useState('')
  const [editing, setEditing] = useState<RoundResult | null>(null)
  const [recording, setRecording] = useState(false)
  const [userInput, setUserInput] = useState('')
  const [userFilter, setUserFilter] = useState('')
  const [cutoffOpen, setCutoffOpen] = useState(false)
  const [summary, setSummary] = useState<CutoffResult | null>(null)
  const closed = rounds.find((r) => r.number === round)?.status === 'closed'
  const results = useQuery({
    queryKey: ['results', config.current_cycle, round, userFilter],
    queryFn: () => userFilter ? api.userResults(round, userFilter) : api.results(round),
    enabled: round > 0,
  })
  const subs = domains.flatMap((d) => d.subdomains)
  const rows = (results.data ?? []).filter((r) => !subdomain || r.subdomain_code === subdomain)

  return (
    <>
      <PageHeading title="Results">
        <div className="results-actions">
          <button className="btn" disabled={!closed} onClick={() => setRecording(true)}>
            <Plus size={18} /> Record score
          </button>
          <button className="btn primary" disabled={!closed || !subs.length} onClick={() => setCutoffOpen(true)}>
            <SlidersHorizontal size={18} /> Apply cutoff
          </button>
        </div>
      </PageHeading>
      <p className="page-hint">Compare scores, correct results and apply qualification cutoffs to closed rounds.</p>
      <section className="panel results-panel">
        <div className="results-toolbar">
          <div className="results-title"><Trophy size={22} /><h2>Leaderboard</h2></div>
          <label className="field">Round
            <select value={round || ''} onChange={(e) => { setRound(Number(e.target.value)); setSummary(null) }}>
              {!rounds.length && <option value="">No rounds</option>}
              {rounds.map((r) => <option key={r.number} value={r.number}>{roundName(r.number)} · {r.status}</option>)}
            </select>
          </label>
          <label className="field">Subdomain
            <select value={subdomain} onChange={(e) => setSubdomain(e.target.value)}>
              <option value="">All subdomains</option>
              {subs.map((s) => <option key={`${s.domain_code}/${s.code}`} value={s.code}>{s.name}</option>)}
            </select>
          </label>
        </div>
        <form className="results-lookup" onSubmit={(e) => { e.preventDefault(); setUserFilter(userInput.trim()) }}>
          <label className="field">User ID<input value={userInput} onChange={(e) => setUserInput(e.target.value)} placeholder="Find a user's results" /></label>
          <button className="btn" disabled={!userInput.trim()}>Find results</button>
          {userFilter && <button type="button" className="btn" onClick={() => { setUserInput(''); setUserFilter('') }}>Clear</button>}
        </form>
        {summary && <p className="cutoff-summary" role="status">
          {summary.subdomain} cutoff {summary.cutoff}: {summary.qualified} qualified, {summary.disqualified} disqualified, {summary.skipped} skipped.
        </p>}
        {!round ? <p className="empty">Create a round to view results.</p> : results.isPending ? (
          <p className="empty" role="status">Loading results…</p>
        ) : results.isError ? (
          <div className="empty" role="alert"><p>{results.error.message}</p><button className="btn" onClick={() => void results.refetch()}>Retry</button></div>
        ) : !rows.length ? <p className="empty">No scored applications for this selection.</p> : (
          <div className="results-table-wrap">
            <table className="results-table">
              <thead><tr><th>Rank</th><th>Application</th><th>Subdomain</th><th>Score</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>{rows.map((r, index) => (
                <tr key={r.application_id}>
                  <td>{userFilter ? '—' : index + 1}</td>
                  <td><strong>{r.application_id}</strong><small>{r.user_id ?? 'Unknown user'}</small></td>
                  <td>{subs.find((s) => s.code === r.subdomain_code)?.name ?? r.subdomain_code ?? '—'}</td>
                  <td><strong>{r.score}</strong></td>
                  <td><span className={'result-status ' + r.status}>{r.status}</span></td>
                  <td><button className="btn" disabled={!closed || !r.user_id} onClick={() => setEditing(r)}><Pencil size={15} /> Edit score</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
      {editing && <ScoreEditor round={round} result={editing} close={() => setEditing(null)} />}
      {recording && <ScoreEditor round={round} close={() => setRecording(false)} />}
      {cutoffOpen && <CutoffEditor round={round} subs={subs.map((s) => ({ code: s.code, name: s.name }))}
        initial={subdomain} close={() => setCutoffOpen(false)} done={(value) => { setSummary(value); setCutoffOpen(false) }} />}
    </>
  )
}

function ScoreEditor({ round, result, close }: { round: number; result?: RoundResult; close: () => void }) {
  const api = useApi()
  const { demo } = useSession()
  const action = useAction()
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const score = Number(form.get('score'))
    const applicationId = result?.application_id ?? String(form.get('application') ?? '').trim()
    const userId = result?.user_id ?? String(form.get('user') ?? '').trim()
    if (applicationId && userId && await action.run(() => api.saveResult(round, applicationId, userId, score), 'Score saved')) close()
  }
  return <Modal title={result ? 'Correct score' : 'Record score'} onClose={() => { if (!action.pending) close() }}>
    <form className="form-stack" onSubmit={submit}>
      <p>{result ? `Application ${result.application_id}. Saving a score resets its status to pending until the cutoff is applied again.` : 'Enter the application and user IDs for the selected round.'}</p>
      {!result && <>
        {demo && <p className="settings-notice">Sample unscored application for demo mode is APP-125, user STU-125.</p>}
        <label className="field">Application ID<input name="application" required /></label>
        <label className="field">User ID<input name="user" required /></label>
      </>}
      <label className="field">Score<input name="score" type="number" min="0" max="9999.9" step="any" required defaultValue={result?.score} /></label>
      {action.error && <p className="error" role="alert">{action.error}</p>}
      <div className="form-actions"><button type="button" className="btn" onClick={close} disabled={action.pending}>Cancel</button>
        <button className="btn primary" disabled={action.pending}>Save score</button></div>
    </form>
  </Modal>
}

function CutoffEditor({ round, subs, initial, close, done }: {
  round: number; subs: { code: string; name: string }[]; initial: string; close: () => void; done: (r: CutoffResult) => void
}) {
  const api = useApi()
  const action = useAction()
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    let result: CutoffResult | undefined
    if (await action.run(async () => {
      result = await api.applyCutoff(round, String(form.get('subdomain')), Number(form.get('cutoff')))
    }, 'Cutoff applied') && result) done(result)
  }
  return <Modal title="Apply cutoff" onClose={() => { if (!action.pending) close() }}>
    <form className="form-stack" onSubmit={submit}>
      <p>For {roundName(round)}, scores at or above the cutoff qualify. Lower scores are disqualified.</p>
      <label className="field">Subdomain<select name="subdomain" required defaultValue={initial || ''}>
        <option value="">Choose subdomain</option>
        {subs.map((s, i) => <option key={`${s.code}-${i}`} value={s.code}>{s.name}</option>)}
      </select></label>
      <label className="field">Cutoff score<input name="cutoff" type="number" min="0" max="9999.9" step="any" required /></label>
      {action.error && <p className="error" role="alert">{action.error}</p>}
      <div className="form-actions"><button type="button" className="btn" onClick={close} disabled={action.pending}>Cancel</button>
        <button className="btn primary" disabled={action.pending}>Apply cutoff</button></div>
    </form>
  </Modal>
}
