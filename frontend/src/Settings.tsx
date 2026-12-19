import { useState, type FormEvent } from 'react'
import { Radio, SlidersHorizontal } from 'lucide-react'
import { useAction, useApi, useIsGod, useSettings, useSetup } from './portal'
import { Confirm, PageHeading, roundName } from './ui'
import { ApiError, type EnrollmentSettings, type Round, type SettingsPatch } from './types'
import './results-settings.css'

export default function Settings() {
  const isGod = useIsGod()
  const setup = useSetup()
  const settings = useSettings()
  const { config, rounds } = setup.data!
  const outOfSync = settings.data && (
    settings.data.current_cycle !== config.current_cycle ||
    rounds.some((r) => r.cycle !== settings.data.current_cycle)
  )
  return <>
    <PageHeading title="Settings">{!isGod && <span className="read-only">Read only</span>}</PageHeading>
    <p className="page-hint">{isGod ? 'Manage' : 'View'} enrollment options and round result publication.</p>
    {settings.isPending ? <p className="empty" role="status">Loading settings…</p> :
      settings.isError || outOfSync ? (
        <div className="settings-notice" role="alert">
          {settings.error?.message ?? 'The enrollment cycle changed. Refresh to load its settings and rounds.'}{' '}
          <button className="btn" disabled={settings.isFetching || setup.isFetching}
            onClick={() => { void setup.refetch(); void settings.refetch() }}>Retry</button>
        </div>
      ) : (
        <SettingsForm initial={settings.data} rounds={rounds}
          refreshing={settings.isFetching || setup.isFetching || setup.isError} />
      )}
  </>
}

type Draft = Omit<EnrollmentSettings, 'current_cycle' | 'quiz_grace_seconds'> & {
  current_cycle: string
  quiz_grace_seconds: string
}

function SettingsForm({ initial, rounds, refreshing }: {
  initial: EnrollmentSettings; rounds: Round[]; refreshing: boolean
}) {
  const api = useApi()
  const action = useAction()
  const [draft, setDraft] = useState<Draft | null>(null)
  const [confirming, setConfirming] = useState(false)
  const values = draft ?? {
    ...initial, current_cycle: String(initial.current_cycle), quiz_grace_seconds: String(initial.quiz_grace_seconds),
  }
  const stale = draft && draft.last_modified_at !== initial.last_modified_at && !action.pending
  const isGod = useIsGod()
  const busy = !isGod || refreshing || action.pending || !!stale
  const cycleChange = Number(values.current_cycle) !== initial.current_cycle
  const published = values.published_rounds
  const added = published.filter((n) => !initial.published_rounds.includes(n))
  const removed = initial.published_rounds.filter((n) => !published.includes(n))
  const publicationChange = added.length > 0 || removed.length > 0
  const patch: SettingsPatch = {}
  if (cycleChange) patch.current_cycle = Number(values.current_cycle)
  if (Number(values.quiz_grace_seconds) !== initial.quiz_grace_seconds)
    patch.quiz_grace_seconds = Number(values.quiz_grace_seconds)
  if (values.enrollment_open !== initial.enrollment_open) patch.enrollment_open = values.enrollment_open
  if (values.domain_selection_enabled !== initial.domain_selection_enabled)
    patch.domain_selection_enabled = values.domain_selection_enabled
  if (publicationChange && !cycleChange) patch.published_rounds = published
  const changed = Object.keys(patch).length > 0

  function update(changes: Partial<Draft>) {
    action.clear()
    setDraft({ ...values, ...changes })
  }

  async function save() {
    if (!changed || stale || busy) return
    await action.run(async () => {
      const saved = await api.saveSettings(patch, initial.last_modified_at)
      const verified = await api.settings()
      const expected = cycleChange ? { ...patch, published_rounds: [] } : patch
      for (const key of Object.keys(expected) as (keyof SettingsPatch)[]) {
        if (JSON.stringify(verified[key]) !== JSON.stringify(expected[key]) ||
            JSON.stringify(saved[key]) !== JSON.stringify(expected[key]))
          throw new ApiError(409, 'The saved settings changed. Review the latest values before trying again.')
      }
      setConfirming(false)
      setDraft(null)
    }, 'Settings saved')
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!changed || stale || busy) return
    action.clear()
    if (cycleChange || publicationChange) setConfirming(true)
    else void save()
  }

  const numbers = [...new Set([...rounds.map((r) => r.number), ...initial.published_rounds])].sort((a, b) => a - b)
  const confirmation = cycleChange
    ? `Switch from ${initial.current_cycle} to ${values.current_cycle}? This changes the cycle for all users and clears the published rounds list. Saved scores stay in their original cycle.`
    : [
        added.length ? `Publish ${added.map(roundName).join(', ')} for ${initial.current_cycle}? Students will see their results.` : '',
        removed.length ? `Unpublish ${removed.map(roundName).join(', ')} for ${initial.current_cycle}? Students will lose access to those results and the next round until you republish. Active timers keep running.` : '',
      ].join(' ').trim()

  return <>
    <form className="settings-stack" onSubmit={submit}>
      <section className="panel settings-panel">
        <div className="settings-heading">
          <span className="stat-icon mint"><SlidersHorizontal size={22} /></span>
          <h2>Enrollment configuration</h2>
        </div>
        <div className="settings-fields">
          <label className="field">Current cycle
            <input type="number" required min={1000} max={9999} step={1} value={values.current_cycle}
              disabled={busy || publicationChange} onChange={(e) => update({ current_cycle: e.target.value })} />
          </label>
          <label className="field">Quiz grace period (seconds)
            <input type="number" required min={0} max={2147483647} step={1} value={values.quiz_grace_seconds}
              disabled={busy} onChange={(e) => update({ quiz_grace_seconds: e.target.value })} />
          </label>
        </div>
        <label className="settings-row">
          <span><strong>Enrollment open</strong><small>Allow candidates to submit applications.</small></span>
          <input type="checkbox" checked={values.enrollment_open} disabled={busy}
            onChange={(e) => update({ enrollment_open: e.target.checked })} />
        </label>
        <label className="settings-row">
          <span><strong>Domain selection</strong><small>Allow candidates to choose domains and subdomains.</small></span>
          <input type="checkbox" checked={values.domain_selection_enabled} disabled={busy}
            onChange={(e) => update({ domain_selection_enabled: e.target.checked })} />
        </label>
      </section>
      <section className="panel settings-panel">
        <div className="settings-heading">
          <span className="stat-icon gold"><Radio size={22} /></span>
          <h2>Result publication</h2>
        </div>
        {cycleChange ? <p className="settings-notice">Save the new cycle before selecting rounds to publish.</p> : <>
          {isGod && <p className="page-hint">Publish closed rounds after applying all cutoffs. Unpublish a round before editing its scores.</p>}
          {publicationChange && <p className="settings-notice">Save or discard publication changes before switching cycles.</p>}
          {!numbers.length && <p className="empty">No rounds available.</p>}
          {numbers.map((number) => {
            const round = rounds.find((r) => r.number === number)
            const checked = published.includes(number)
            const canPublish = (round?.status === 'closed' && !round.grading_in_progress) || initial.published_rounds.includes(number)
            return <label className="settings-row" key={number}>
              <span><strong>{roundName(number)}</strong>
                <small>{added.includes(number) ? 'Will publish when saved' : removed.includes(number) ? 'Will unpublish when saved' :
                  checked ? 'Published' : !isGod ? 'Not published' : round?.grading_in_progress ? 'Finish MCQ grading in Evaluation.' :
                  canPublish ? 'Not published' : 'Close the round to publish results.'}</small>
              </span>
              <input type="checkbox" aria-label={`Publish ${roundName(number)}`} checked={checked}
                disabled={busy || !canPublish}
                onChange={(e) => update({ published_rounds: e.target.checked
                  ? [...published, number].sort((a, b) => a - b) : published.filter((n) => n !== number) })} />
            </label>
          })}
        </>}
      </section>
      {stale ? <p className="error" role="alert">Settings changed while you were editing. Discard your draft to review the latest settings.</p> :
        !confirming && action.error && <p className="error" role="alert">{action.error}</p>}
      {isGod && <div className="form-actions">
        <button type="button" className="btn" disabled={(!changed && !stale) || action.pending}
          onClick={() => { setConfirming(false); setDraft(null); action.clear() }}>Discard changes</button>
        <button className="btn primary" disabled={!changed || busy}>Save settings</button>
      </div>}
    </form>
    {isGod && confirming && !stale && <Confirm title={cycleChange ? 'Change enrollment cycle' : 'Confirm publication changes'}
      description={confirmation} confirmLabel={cycleChange ? 'Change cycle' : 'Confirm changes'}
      pending={action.pending} error={action.error} onClose={() => { setConfirming(false); action.clear() }}
      onConfirm={() => void save()} />}
  </>
}
