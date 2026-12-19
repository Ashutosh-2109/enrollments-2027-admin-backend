import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Radio, SlidersHorizontal } from 'lucide-react'
import { useAction, useCatalog, useSession } from './portal'
import { PageHeading, roundName } from './ui'
import type { EnrollmentSettings, Round, SettingsSnapshot } from './types'
import './results-settings.css'

export default function Settings() {
  const { config, rounds } = useCatalog()
  const { api } = useSession()
  const settings = useQuery({
    queryKey: ['settings', config.current_cycle],
    queryFn: () => api.settings(),
  })
  const initial: SettingsSnapshot = settings.data ?? { ...config.flags, published_rounds: null }
  return <>
    <PageHeading title="Settings" />
    <p className="page-hint">Manage enrollment options and round result publication.</p>
    {settings.isPending ? <p className="empty" role="status">Loading settings…</p> : <>
      {settings.isError && <div className="settings-notice" role="alert">{settings.error.message}{' '}
        <button className="btn" onClick={() => void settings.refetch()}>Retry</button>
      </div>}
      <SettingsForm key={JSON.stringify(initial)} initial={initial} rounds={rounds} editable={settings.isSuccess} />
    </>}
  </>
}

function SettingsForm({ initial, rounds, editable }: {
  initial: SettingsSnapshot; rounds: Round[]; editable: boolean
}) {
  const [values, setValues] = useState(initial)
  const [replacing, setReplacing] = useState(false)
  const [roundText, setRoundText] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [validation, setValidation] = useState('')
  const { api } = useSession()
  const action = useAction()
  const changed = values.enrollment_open !== initial.enrollment_open ||
    values.domain_selection_enabled !== initial.domain_selection_enabled ||
    JSON.stringify(values.published_rounds) !== JSON.stringify(initial.published_rounds) || replacing

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setValidation('')
    const patch: Partial<EnrollmentSettings> = {}
    if (values.enrollment_open !== initial.enrollment_open) patch.enrollment_open = values.enrollment_open
    if (values.domain_selection_enabled !== initial.domain_selection_enabled)
      patch.domain_selection_enabled = values.domain_selection_enabled
    if (replacing) {
      const parts = roundText.trim() ? roundText.split(',').map((part) => part.trim()) : []
      if (!confirmed || parts.some((part) => !/^[0-9]{1,2}$/.test(part) || Number(part) < 1)) {
        setValidation('Enter comma separated round numbers from 1 to 99 and confirm the replacement.')
        return
      }
      patch.published_rounds = [...new Set(parts.map(Number))].sort((a, b) => a - b)
    } else if (values.published_rounds && JSON.stringify(values.published_rounds) !== JSON.stringify(initial.published_rounds)) {
      patch.published_rounds = values.published_rounds
    }
    if (editable && Object.keys(patch).length)
      await action.run(async () => { await api.saveSettings(patch) }, 'Settings saved')
  }

  function discard() {
    setValues(initial)
    setReplacing(false)
    setRoundText('')
    setConfirmed(false)
    setValidation('')
    action.clear()
  }

  function publish(number: number, checked: boolean) {
    const current = values.published_rounds ?? []
    setValues({ ...values, published_rounds: checked
      ? [...new Set([...current, number])].sort((a, b) => a - b)
      : current.filter((n) => n !== number) })
  }

  const numbers = [...new Set([...rounds.map((r) => r.number), ...(values.published_rounds ?? [])])].sort((a, b) => a - b)
  return <form className="settings-stack" onSubmit={submit}>
    <section className="panel settings-panel">
      <div className="settings-heading"><span className="stat-icon mint"><SlidersHorizontal size={22} /></span><h2>Enrollment configuration</h2></div>
      <label className="settings-row"><span><strong>Enrollment open</strong><small>Allow candidates to submit applications.</small></span>
        <input type="checkbox" checked={values.enrollment_open} disabled={!editable || action.pending}
          onChange={(e) => setValues({ ...values, enrollment_open: e.target.checked })} /></label>
      <label className="settings-row"><span><strong>Domain selection</strong><small>Allow candidates to choose domains and subdomains.</small></span>
        <input type="checkbox" checked={values.domain_selection_enabled} disabled={!editable || action.pending}
          onChange={(e) => setValues({ ...values, domain_selection_enabled: e.target.checked })} /></label>
    </section>
    <section className="panel settings-panel">
      <div className="settings-heading"><span className="stat-icon gold"><Radio size={22} /></span><h2>Result publication</h2></div>
      <p className="page-hint">Publish results after scores and cutoffs have been reviewed.</p>
      {values.published_rounds === null ? (replacing ? <div className="form-stack">
        <p className="settings-notice">The current publication list is unavailable. Enter the complete list to replace it. Any omitted rounds will be unpublished.</p>
        <label className="field">Published round numbers<input value={roundText} onChange={(e) => setRoundText(e.target.value)} placeholder="1, 2" /></label>
        <label className="settings-row"><span>Replace the entire publication list</span>
          <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} /></label>
        <button type="button" className="btn" onClick={() => { setReplacing(false); setConfirmed(false); setRoundText(''); setValidation('') }}>Cancel replacement</button>
      </div> : <div className="form-stack">
        <p className="settings-notice">The API does not expose the current publication list for reading. Saving enrollment options will preserve it.</p>
        <button type="button" className="btn" disabled={!editable} onClick={() => setReplacing(true)}>Set publication list</button>
      </div>) : !numbers.length ? <p className="empty">No rounds available.</p> : <>
        <p className="page-hint">Publication status reflects the last response in this session.</p>
        {numbers.map((number) => {
          const round = rounds.find((r) => r.number === number)
          const published = values.published_rounds!.includes(number)
          return <label className="settings-row" key={number}>
            <span><strong>{roundName(number)}</strong><small>{published ? 'Published' : round?.status === 'closed' ? 'Not published' : 'Close the round to publish results.'}</small></span>
            <input type="checkbox" aria-label={`Publish ${roundName(number)}`} checked={published}
              disabled={!editable || action.pending || (!published && round?.status !== 'closed')}
              onChange={(e) => publish(number, e.target.checked)} />
          </label>
        })}
      </>}
    </section>
    {(validation || action.error) && <p className="error" role="alert">{validation || action.error}</p>}
    <div className="form-actions"><button type="button" className="btn" disabled={!changed || action.pending} onClick={discard}>Discard changes</button>
      <button className="btn primary" disabled={!editable || !changed || action.pending || (replacing && !confirmed)}>Save settings</button></div>
  </form>
}
