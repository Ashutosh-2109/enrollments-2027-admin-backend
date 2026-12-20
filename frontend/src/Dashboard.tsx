import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  ChevronRight,
  CirclePlus,
  Disc3,
  GitFork,
  GraduationCap,
  Layers3,
  ListMusic,
  RefreshCw,
  Shapes,
  ShieldCheck,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { useIsFetching, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCatalog, useQuestions, useSession, useSettings } from './portal'
import { Album, roundName, AllLink, PageHeading, RoundBadge } from './ui'

export default function Dashboard() {
  const { domains, rounds, config } = useCatalog()
  const settings = useSettings()
  const { api, notify, admin } = useSession()
  const isGod = admin.role === 'god'
  const counts = useQuery({
    queryKey: ['account-counts'],
    queryFn: () => api.counts(),
    staleTime: 5 * 60 * 1000,
  })
  const questions = useQuestions()
  const busy = useIsFetching() > 0
  const client = useQueryClient()
  const active = rounds.find((r) => r.status === 'active')
  const subCount = domains.reduce((count, d) => count + d.subdomains.length, 0)
  const stats = [
    { label: 'Domains', value: domains.length, icon: Shapes, to: '/domains', color: 'purple' },
    { label: 'Subdomains', value: subCount, icon: GitFork, to: '/domains?expanded=1', color: 'peach' },
    { label: 'Rounds', value: rounds.length, icon: Disc3, to: '/rounds', color: 'mint' },
    { label: 'Questions', value: questions.data?.length, icon: BookOpen, to: '/questions', color: 'pink' },
  ]
  const shortcuts = [
    isGod ? { to: '/domains?new=1', label: 'Add domain', icon: Layers3 }
      : { to: '/candidates/evaluation', label: 'Evaluate submissions', icon: GraduationCap },
    isGod ? { to: '/rounds?new=1', label: 'Create round', icon: ListMusic }
      : { to: '/results', label: 'View results', icon: ListMusic },
    { to: '/questions?new=1', label: 'Add question', icon: CirclePlus },
  ]
  const accounts = [
    { label: 'Students', value: counts.data?.students, icon: GraduationCap, color: 'sky' },
    { label: 'Admins', value: counts.data?.admins, icon: ShieldCheck, color: 'gold' },
  ]
  const start = Math.max(0, Math.min(rounds.findIndex((r) => r === active) - 1, rounds.length - 3))
  const visible = rounds.slice(start, start + 3)
  async function refresh() {
    try {
      await client.invalidateQueries({}, { throwOnError: true })
      notify('Dashboard refreshed')
    } catch {
      notify('Refresh failed. Check your connection.')
    }
  }
  return (
    <>
      <PageHeading title="Dashboard">
        <button className="refresh" disabled={busy} onClick={refresh}>
          <RefreshCw size={16} className={busy ? 'spin' : ''} />
          Refresh
        </button>
      </PageHeading>
      <section className="hero">
        <img className="deck" alt="" src="/turntable.svg" />
        <div className="hero-copy">
          <div className="now">
            <span className={'levels ' + (active ? 'playing' : '')} aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
              <i />
            </span>
            {active ? 'Now playing' : 'On standby'}
          </div>
          <div className="current">
            <h2>{active ? roundName(active.number) : 'No active round'}</h2>
            {active && <RoundBadge status="active" />}
          </div>
          <Link className="btn" to={active ? '/rounds?round=' + active.number : '/rounds'}>
            {active ? 'View round' : isGod ? 'Manage rounds' : 'View rounds'} <ArrowUpRight size={17} />
          </Link>
        </div>
      </section>
      <div className="stats">
        {stats.map(({ label, value, icon: Icon, to, color }) => (
          <Link to={to} key={label} className="panel stat">
            <span className={'stat-icon ' + color}>
              <Icon size={24} strokeWidth={1.85} />
            </span>
            <div>
              <span>{label}</span>
              <strong>{value ?? '—'}</strong>
            </div>
            <ArrowUpRight className="stat-arrow" size={17} />
          </Link>
        ))}
        {accounts.map(({ label, value, icon: Icon, color }) => (
          <div className="panel stat account-stat" key={label}>
            <span className={'stat-icon ' + color}>
              <Icon size={24} strokeWidth={1.85} />
            </span>
            <div>
              <span>{label}</span>
              <strong>{value?.toLocaleString('en-IN') ?? '—'}</strong>
            </div>
          </div>
        ))}
      </div>
      {counts.isError && (
        <div className="load-error" role="alert">
          Could not refresh student and admin counts.
          <button className="btn" onClick={() => void counts.refetch()} disabled={counts.isFetching}>
            Retry
          </button>
        </div>
      )}
      {questions.isError && (
        <div className="load-error">
          Could not load question counts.{' '}
          <button className="btn" onClick={() => void questions.refetch()}>
            Retry
          </button>
        </div>
      )}
      <div className="dashboard-bottom">
        <section className="panel">
          <div className="panel-title">
            <h2>Rounds overview</h2>
            <AllLink to="/rounds" />
          </div>
          {visible.length === 0 ? (
            <p className="empty">{isGod ? 'Create your first round to get started.' : 'No rounds yet.'}</p>
          ) : (
            visible.map((r) => {
              const count = questions.data?.filter((q) => q.round_number === r.number).length
              return (
                <Link key={r.number} className="track" to={'/rounds?round=' + r.number}>
                  <Album number={r.number} />
                  <strong>
                    {roundName(r.number)}
                    {r.status === 'closed' && settings.isSuccess && settings.data.current_cycle === config.current_cycle &&
                      settings.data.published_rounds.includes(r.number) &&
                      <small className="published-label">Results published</small>}
                  </strong>
                  <span className="track-count">
                    {count ?? '—'} question{count === 1 ? '' : 's'}
                  </span>
                  <RoundBadge status={r.status} />
                  <ChevronRight size={17} />
                </Link>
              )
            })
          )}
        </section>
        <section className="panel actions-panel">
          <div className="panel-title">
            <h2>Quick actions</h2>
          </div>
          {shortcuts.map(({ label, to, icon: Icon }) => (
            <Link key={to} to={to} className="shortcut">
              <Icon size={20} />
              {label}
              <ArrowRight size={18} />
            </Link>
          ))}
        </section>
      </div>
    </>
  )
}
