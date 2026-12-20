import { useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useAction, useSession } from './portal'
import { Confirm, Modal, PageHeading } from './ui'
import type { Admin } from './types'
import { initials } from './Candidates'
import { localBackend } from './runtime'
import './admins.css'

export default function Admins() {
  const { admin, api, demo } = useSession()
  const accounts = useQuery({ queryKey: ['admins'], queryFn: () => api.admins(), staleTime: 0, gcTime: 0 })
  const [adding, setAdding] = useState(false)
  const [target, setTarget] = useState<Admin>()
  const action = useAction()
  const promote = target?.role === 'admin'
  const close = () => { setTarget(undefined); action.clear() }

  return <>
    <PageHeading title="Admins">
      <button className="btn primary" onClick={() => setAdding(true)}><Plus size={18}/> Add admin</button>
    </PageHeading>
    <section className="panel role-manager" aria-label="Admin directory">
      {accounts.isPending && <p className="empty" role="status">Loading admins…</p>}
      {accounts.isError && <div className="empty" role="alert">{accounts.error.message}
        <button className="btn" onClick={() => void accounts.refetch()}>Retry</button></div>}
      {accounts.isSuccess && <ul>{accounts.data.map(person => <li key={person.id}>
        <div className="admin-identity">
          <span className="avatar" aria-hidden="true">{initials(person.name)}</span>
          <div>
            <strong>{person.name}{person.id === admin.id && ' (you)'}</strong>
            <small>{person.email}</small>
            <span className={'access-badge ' + person.role}>{person.role === 'god' ? 'Super admin' : 'Admin'}</span>
          </div>
        </div>
        <div className="admin-uid"><small>{demo ? 'Demo ID' : 'Firebase UID'}</small><code>{person.id}</code></div>
        {person.id !== admin.id && <button className="btn" onClick={() => setTarget(person)}>
          {person.role === 'god' ? 'Make admin' : 'Make super admin'}
        </button>}
      </li>)}</ul>}
    </section>
    {adding && <AddAdmin close={() => setAdding(false)}/>}
    {target && <Confirm title={promote ? 'Grant full access?' : 'Remove full access?'}
      description={target.name + ' (' + target.email + ') ' + (promote
        ? 'will be able to change scores, publish results and manage other admins.'
        : 'will keep access to questions, first-time scoring and read-only views.')}
      confirmLabel={promote ? 'Grant access' : 'Remove access'} pending={action.pending} error={action.error}
      onClose={() => !action.pending && close()} onConfirm={async () => {
        if (await action.run(() => api.changeRole(target, promote ? 'god' : 'admin'), 'Role updated')) close()
      }}/>}
  </>
}

function AddAdmin({ close }: { close: () => void }) {
  const { api, demo } = useSession()
  const client = useQueryClient()
  const action = useAction()

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const name = String(form.get('name')).trim()
    const email = String(form.get('email')).trim()
    if (await action.run(async () => {
      await api.addAdmin({ name, email })
      await client.invalidateQueries({ queryKey: ['account-counts'] })
    }, 'Admin added')) close()
  }

  return <Modal title="Add admin" onClose={() => !action.pending && close()}>
    <form className="form-stack" onSubmit={submit}>
      <p>New admins get the Admin role. You can promote them to Super admin later.</p>
      <label className="field">Full name
        <input name="name" required maxLength={100} pattern=".*\S.*" autoComplete="off" />
      </label>
      <label className="field">Google account email
        <input name="email" type="email" required autoComplete="off" placeholder={localBackend ? 'name@example.com' : undefined}/>
      </label>
      <p className="admin-hint">{demo ? 'Demo accounts are saved in this browser only.'
        : localBackend ? 'Use an @example.com address. The local Firebase emulator will create or reuse its UID.'
        : 'Firebase will reuse the existing UID or create one. The admin must sign in with this Google account.'}</p>
      {action.error && <p role="alert" className="error">{action.error}</p>}
      <div className="form-actions">
        <button type="button" className="btn" disabled={action.pending} onClick={close}>Cancel</button>
        <button className="btn primary" disabled={action.pending}>{action.pending ? 'Adding…' : 'Add admin'}</button>
      </div>
    </form>
  </Modal>
}
