import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowUpRight, Pencil, Plus, Trash2 } from 'lucide-react'
import { useAction, useApi, useCatalog, useIsGod } from './portal'
import { Confirm, Drawer, Modal, PageHeading } from './ui'
import type { CatalogItem, Domain } from './types'

type Edit = { parent?: Domain; item?: CatalogItem; remove?: boolean }
const palette = ['purple', 'pink', 'peach', 'mint']
const colors: Record<string, string> = { TECH: 'purple', DESIGN: 'pink', MGMT: 'peach', MANAGEMENT: 'peach' }

export default function Domains() {
  const isGod = useIsGod()
  const { domains } = useCatalog()
  const api = useApi()
  const [params, setParams] = useSearchParams()
  const expanded = params.get('expanded') === '1'
  const current = domains.find((d) => d.code === params.get('manage'))
  const [edit, setEdit] = useState<Edit | null>(null)
  const dialog = params.get('new') === '1' ? ({} as Edit) : edit
  const { run, error, clear, pending } = useAction()
  const [validation, setValidation] = useState('')
  const parent = dialog?.parent
  const item = dialog?.item
  const kind = parent ? 'subdomain' : 'domain'
  function close() {
    if (params.has('new')) setParams({}, { replace: true })
    setEdit(null)
    setValidation('')
    clear()
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setValidation('')
    const fields = new FormData(e.currentTarget)
    const code = item?.code ?? String(fields.get('code')).trim()
    const name = String(fields.get('name')).trim()
    const desc = String(fields.get('desc')).trim()
    if (!code || !name || /[#/]/.test(code) || ['.', '..'].includes(code))
      return setValidation('Enter a name and a valid code without # or /.')
    if (!item && parent && domains.some((d) => d.subdomains.some((s) => s.code === code)))
      return setValidation('That subdomain code is already in use. Choose a unique code.')
    const value = { code, name, desc }
    if (
      await run(
        () => (parent ? api.saveSubdomain(parent.code, value, !!item) : api.saveDomain(value, !!item)),
        name + (item ? ' updated' : ' added'),
      )
    )
      close()
  }
  async function remove() {
    if (!item) return
    if (
      await run(
        () => (parent ? api.deleteSubdomain(parent.code, item.code) : api.deleteDomain(item.code)),
        item.name + ' deleted',
      )
    ) {
      close()
      if (!parent) setParams({}, { replace: true })
    }
  }
  function buttons(item: CatalogItem, parent?: Domain) {
    if (!isGod) return null
    return (
      <div className="row-actions">
        <button
          className="icon-btn"
          aria-label={'Edit ' + item.name}
          onClick={() => setEdit({ parent, item })}
        >
          <Pencil />
        </button>
        <button
          className="icon-btn"
          aria-label={'Delete ' + item.name}
          onClick={() => setEdit({ parent, item, remove: true })}
        >
          <Trash2 />
        </button>
      </div>
    )
  }
  function children(d: Domain) {
    return (
      <div className="children">
        {d.subdomains.map((sub) => (
          <div className="child" key={sub.code}>
            <Link to={'/questions?' + new URLSearchParams({ domain: d.code, subdomain: sub.code })}>
              <strong>
                {sub.name}
                <ArrowUpRight size={14} />
              </strong>
              <small>{sub.code}</small>
              {sub.desc && <p>{sub.desc}</p>}
            </Link>
            {buttons(sub, d)}
          </div>
        ))}
        {!d.subdomains.length && <p className="empty">No subdomains yet.</p>}
        {isGod && <button className="btn" onClick={() => setEdit({ parent: d })}>
          <Plus size={16} />
          Add subdomain
        </button>}
      </div>
    )
  }
  return (
    <>
      <PageHeading title={expanded ? 'Subdomains' : 'Domains'}>
        {isGod ? <button className="btn primary" onClick={() => setEdit({})}>
          <Plus size={18} />
          Add domain
        </button> : <span className="read-only">Read only</span>}
      </PageHeading>
      <div className="domain-tabs">
        <Link to="/domains" aria-current={!expanded ? 'page' : undefined}>
          Domains
        </Link>
        <Link to="/domains?expanded=1" aria-current={expanded ? 'page' : undefined}>
          Subdomains
        </Link>
      </div>
      {!domains.length && <div className="empty panel">No domains yet.</div>}
      <div className="domain-grid">
        {domains.map((d, i) => (
          <article key={d.code} className="panel domain-card">
            <div className={'domain-art ' + (colors[d.code.toUpperCase()] || palette[i % palette.length])}>
              <div className="mini-record" />
              <span>{d.code}</span>
            </div>
            <div className="domain-body">
              <div className="domain-heading">
                <h2>{d.name}</h2>
                {buttons(d)}
              </div>
              {!expanded && d.desc && <p>{d.desc}</p>}
              {expanded ? (
                children(d)
              ) : (
                <>
                  <div className="chips">
                    {d.subdomains.map((s) => (
                      <Link
                        key={s.code}
                        title={s.name + ' questions'}
                        to={'/questions?' + new URLSearchParams({ domain: d.code, subdomain: s.code })}
                      >
                        {s.name}
                      </Link>
                    ))}
                    {!d.subdomains.length && <small>No subdomains yet</small>}
                  </div>
                  <button className="btn" onClick={() => setParams({ manage: d.code })}>
                    {isGod ? 'Manage' : 'View'} subdomains <ArrowUpRight size={16} />
                  </button>
                </>
              )}
            </div>
          </article>
        ))}
      </div>
      {current && (
        <Drawer title={current.name} onClose={() => setParams({}, { replace: true })}>
          <h3>Subdomains ({current.subdomains.length})</h3>
          {children(current)}
        </Drawer>
      )}
      {isGod && dialog &&
        (dialog.remove ? (
          <Confirm
            title={'Delete ' + item?.name + '?'}
            onClose={close}
            description={
              parent
                  ? 'This removes the subdomain from the catalog. Linked questions or applications in any cycle will block deletion.'
                : 'This permanently removes the domain. Remove its subdomains first.'
            }
            pending={pending}
            error={error}
            onConfirm={remove}
          />
        ) : (
          <Modal
            title={(item ? 'Edit ' : 'Add ') + kind}
            onClose={() => {
              if (!pending) close()
            }}
          >
            <form className="form-stack" onSubmit={save}>
              {parent && (
                <p>
                  Parent domain: <strong>{parent.name}</strong>
                </p>
              )}
              <label className="field">
                Name
                <input
                  name="name"
                  required
                  defaultValue={item?.name}
                  placeholder={parent ? 'Web Development' : 'Technical'}
                />
              </label>
              <label className="field">
                Code
                <input
                  name="code"
                  required
                  readOnly={!!item}
                  defaultValue={item?.code}
                  placeholder={parent ? 'WEB' : 'TECH'}
                />
                <small>Codes are permanent. Use a unique short code.</small>
              </label>
              <label className="field">
                Description (optional)
                <textarea rows={3} name="desc" defaultValue={item?.desc} />
              </label>
              {(validation || error) && (
                <p className="error" role="alert">
                  {validation || error}
                </p>
              )}
              <div className="form-actions">
                <button className="btn" type="button" disabled={pending} onClick={close}>
                  Cancel
                </button>
                <button className="btn primary" disabled={pending}>
                  {item ? 'Save changes' : 'Add ' + kind}
                </button>
              </div>
            </form>
          </Modal>
        ))}
    </>
  )
}
