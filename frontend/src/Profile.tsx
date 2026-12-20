import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { LogOut, ShieldCheck } from 'lucide-react'
import { useAction, useSession } from './portal'
import { Confirm, PageHeading } from './ui'
import type { Admin } from './types'
import { initials } from './Candidates'
import { localBackend } from './runtime'

export default function Profile() {
  const { admin, demo, logout } = useSession()
  return <>
    <PageHeading title="Account"/>
    <div className={admin.role === 'god' ? 'account-columns' : undefined}>
      <section className="panel admin-profile candidate-detail">
        <div className="profile-band"><span className="avatar">{initials(admin.name)}</span>
          <div><h2>{admin.name}</h2><p>{admin.role === 'god' ? 'Super admin' : 'Admin'}</p></div>
          <img src="/cassette.svg" alt=""/>
        </div>
        <dl>
          <dt>Email</dt><dd>{admin.email}</dd>
          <dt>Admin ID</dt><dd>{admin.id}</dd>
          <dt>Signed in with</dt><dd>{demo ? 'Demo mode' : localBackend ? 'Local Firebase emulator' : 'Google'}</dd>
          {admin.created_at && <><dt>Member since</dt><dd>{new Date(admin.created_at).toLocaleDateString('en-IN', {dateStyle: 'long'})}</dd></>}
        </dl>
        <button className="btn primary" onClick={() => void logout()}><LogOut size={17}/> Log out of this session</button>
      </section>
      {admin.role === 'god' && <RoleManager/>}
    </div>
  </>
}

function RoleManager() {
  const { admin, api } = useSession()
  const accounts = useQuery({queryKey: ['admins'], queryFn: () => api.admins()})
  const [target, setTarget] = useState<Admin>()
  const action = useAction()
  const promote = target?.role === 'admin'
  const close = () => {setTarget(undefined); action.clear()}
  return <section className="panel role-manager">
    <h2><ShieldCheck size={22}/> Admin access</h2>
    <p>Super admins can manage all portal settings, scores and roles. Another super admin can change your role.</p>
    {accounts.isPending && <p role="status">Loading admins…</p>}
    {accounts.isError && <div role="alert">{accounts.error.message}
      <button className="btn" onClick={() => void accounts.refetch()}>Retry</button></div>}
    <ul>{accounts.data?.map(person => <li key={person.id}>
      <div><strong>{person.name}{person.id === admin.id && ' (you)'}</strong>
        <small>{person.email}</small>
        <span className={'access-badge ' + person.role}>{person.role === 'god' ? 'Super admin' : 'Admin'}</span>
      </div>
      {person.id !== admin.id && <button className="btn" onClick={() => setTarget(person)}>
        {person.role === 'god' ? 'Make admin' : 'Make super admin'}
      </button>}
    </li>)}</ul>
    {target && <Confirm title={promote ? 'Grant full access?' : 'Remove full access?'}
      description={target.name + ' (' + target.email + ') ' + (promote
        ? 'will be able to change scores, publish results and manage other admins.'
        : 'will keep access to questions, first-time scoring and read-only views.')}
      confirmLabel={promote ? 'Grant access' : 'Remove access'} pending={action.pending} error={action.error}
      onClose={() => !action.pending && close()} onConfirm={async () => {
        if (await action.run(() => api.changeRole(target, promote ? 'god' : 'admin'), 'Role updated')) close()
      }}/>}
  </section>
}
