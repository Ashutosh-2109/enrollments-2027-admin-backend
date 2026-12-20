import { LogOut } from 'lucide-react'
import { useSession } from './portal'
import { PageHeading } from './ui'
import { initials } from './Candidates'
import { localBackend } from './runtime'

export default function Profile() {
  const { admin, demo, logout } = useSession()
  return <>
    <PageHeading title="Account"/>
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
  </>
}
