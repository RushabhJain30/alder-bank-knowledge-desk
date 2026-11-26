import { useEffect, useRef, useState } from 'react'
import type { FormEvent, MouseEvent } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'

type Employee = { id: string; name: string; department: string }
type DocumentInfo = { id: string; title: string; department: string; published: string; current: boolean }
type Passage = { id: string; excerpt: string }
type OpenDocument = DocumentInfo & { passages: Passage[] }
type Hit = DocumentInfo & { snippet: string }
type Source = { id: string; title: string; passageId: string; excerpt: string }
type Answer = { claims: { text: string; source: Source }[] }
type Mode = 'demo' | 'live'
type Experience = 'Search' | 'Ask'

const wireQuestion = 'A customer requested a wire transfer after today’s cutoff. What should I tell them?'
const dateFormat = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' })

function sourceLink(id: string, passageId?: string) {
  const params = new URLSearchParams({ source: id })
  if (passageId) params.set('passage', passageId)
  return '?' + params
}

function readLocation() {
  const params = new URLSearchParams(location.search)
  return { id: params.get('source'), passageId: params.get('passage') }
}

function Metadata({ document }: { document: DocumentInfo }) {
  return <p className="meta">
    <span>{document.department}</span>
    <span>Effective <time dateTime={document.published}>{dateFormat.format(new Date(document.published))}</time></span>
    <span className={document.current ? 'current' : ''}>{document.current ? 'Current' : 'Superseded'}</span>
  </p>
}

class ApiError extends Error {
  constructor(readonly status: number) { super('Request failed') }
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, options)
  if (!response.ok) throw new ApiError(response.status)
  return response.json()
}

function explain(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Choose a demo employee to sign in.'
    if (error.status === 404) return 'This source is unavailable for this employee.'
    if (error.status === 409) return 'Live AI requires an API key. Choose Demo excerpts to continue.'
  }
  return 'The service could not complete the request. Try again.'
}

function App() {
  const [employee, setEmployee] = useState<Employee | null>(null)
  const [experience, setExperience] = useState<Experience>('Search')
  const [mode, setMode] = useState<Mode>('demo')
  const [query, setQuery] = useState('')
  const [department, setDepartment] = useState('')
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [error, setError] = useState('')
  const [sessionError, setSessionError] = useState('')
  const [loading, setLoading] = useState(false)
  const [switching, setSwitching] = useState(true)
  const [{ id: sourceId, passageId }, setSourceLocation] = useState(readLocation)
  const [source, setSource] = useState<OpenDocument | null>(null)
  const [sourceError, setSourceError] = useState('')
  const selectedPassage = useRef<HTMLParagraphElement>(null)
  const origin = useRef<HTMLAnchorElement | null>(null)
  const request = useRef<AbortController | null>(null)
  const preview = useRef<HTMLElement>(null)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    api<Employee>('/session').then(setEmployee).catch((failure) => {
      if (!(failure instanceof ApiError && failure.status === 401)) setSessionError(explain(failure))
    }).finally(() => setSwitching(false))
    const pop = () => setSourceLocation(readLocation())
    window.addEventListener('popstate', pop)
    return () => window.removeEventListener('popstate', pop)
  }, [])

  useEffect(() => {
    setSource(null)
    setSourceError('')
    if (!employee || !sourceId) return
    const controller = new AbortController()
    api<OpenDocument>('/documents/' + encodeURIComponent(sourceId), {signal: controller.signal})
      .then(document => {
        if (!controller.signal.aborted) setSource(document)
      }).catch((failure) => {
        if (!controller.signal.aborted) setSourceError(explain(failure))
      })
    return () => controller.abort()
  }, [employee, sourceId])

  useEffect(() => {
    selectedPassage.current?.scrollIntoView({ block: 'nearest' })
  }, [source, passageId])

  function resetResults() {
    request.current?.abort()
    setLoading(false)
    setHits(null)
    setAnswer(null)
    setError('')
  }

  async function signIn(id: string) {
    if (!id) return
    resetResults()
    setSwitching(true)
    setEmployee(null)
    setSource(null)
    setSourceError('')
    setSessionError('')
    try {
      setEmployee(await api<Employee>('/session', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({employee: id}),
      }))
    } catch (failure) {
      setSessionError(explain(failure))
    } finally { setSwitching(false) }
  }

  async function run(value: string) {
    if (!employee || !value.trim()) return
    resetResults()
    const controller = new AbortController()
    request.current = controller
    setQuery(value)
    setLoading(true)
    try {
      if (experience === 'Search') {
        const params = new URLSearchParams({q: value, department})
        const result = await api<Hit[]>('/search?' + params, {signal: controller.signal})
        if (!controller.signal.aborted) setHits(result)
      } else {
        const result = await api<Answer>('/ask', {
          method: 'POST', signal: controller.signal, headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({query: value, department, mode}),
        })
        if (!controller.signal.aborted) setAnswer(result)
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(explain(failure))
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  function openSource(event: MouseEvent<HTMLAnchorElement>, id: string, passage?: string) {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    if (sourceId !== id || passageId !== (passage ?? null)) {
      history.pushState(null, '', sourceLink(id, passage))
      setSourceLocation(readLocation())
    }
    origin.current = event.currentTarget
    requestAnimationFrame(() => preview.current?.focus())
  }

  function closeSource() {
    history.pushState(null, '', location.pathname)
    setSourceLocation(readLocation())
    setSource(null)
    setSourceError('')
    if (origin.current?.isConnected) origin.current.focus()
    else input.current?.focus()
  }

  function submit(event: FormEvent) { event.preventDefault(); void run(query) }

  return <>
    <header><div className="nav">
      <h1 className="brand">Alder Bank <span>Knowledge Desk</span></h1>
      <label className="identity">Demo employee
        <select value={employee?.id ?? ''} onChange={event => void signIn(event.target.value)} disabled={switching}>
          <option value="" disabled>{switching ? 'Loading employees…' : 'Choose an employee'}</option>
          <option value="maya">Maya Chen · People</option><option value="noah">Noah Patel · Payments</option>
        </select>
      </label>
    </div></header>
    <main>
      <section className="workspace" aria-label="Knowledge workspace">
        <div className="toolbar">
          <div className="tabs" role="group" aria-label="Experience">
            {(['Search', 'Ask'] as const).map(tab => <button key={tab} aria-pressed={experience === tab}
              onClick={() => { setExperience(tab); resetResults() }}>{tab}</button>)}
          </div>
          {experience === 'Ask' && <label className="field">Answer mode
            <select value={mode} onChange={event => { setMode(event.target.value as Mode); resetResults() }}>
              <option value="demo">Demo excerpts</option><option value="live">Live AI</option>
            </select>
          </label>}
        </div>
        <form onSubmit={submit}>
          <label className="sr-only" htmlFor="query">{experience === 'Search' ? 'Search documents' : 'Ask a question'}</label>
          <div className="query"><span aria-hidden="true" className="search-icon"></span>
            <input id="query" ref={input} placeholder={experience === 'Search' ? 'Search policies, runbooks, and payments guides' : 'Ask about a policy or process'}
              value={query} onChange={event => setQuery(event.target.value)} maxLength={300} required />
            <button className="primary" disabled={!employee || loading || !query.trim()}>{experience}</button>
          </div>
          <div className="filters">
            <label className="field">Department
              <select value={department} onChange={event => { setDepartment(event.target.value); resetResults() }}>
                <option value="">All departments</option><option>People</option><option>Technology</option><option>Payments</option>
              </select>
            </label>
          </div>
          {experience === 'Ask' && <div className="example"><span>Example question</span>
            <button type="button" disabled={!employee || loading} onClick={() => void run(wireQuestion)}>{wireQuestion}</button>
          </div>}
        </form>
      </section>
      <div className="columns">
        <section aria-labelledby="results-heading" className="results">
          <h2 id="results-heading">{experience === 'Search' ? 'Search results' : 'Answer'}</h2>
          <div aria-live="polite">
            {sessionError && <p className="notice error" role="alert">{sessionError}</p>}
            {error && <p className="notice error" role="alert">{error}</p>}
            {loading && <p className="notice">{experience === 'Search' ? 'Searching documents…' : 'Looking for relevant passages…'}</p>}
            {!loading && !error && !hits && !answer && <p className="notice">
              {employee ? (experience === 'Search' ? 'Enter a title or keywords to find documents.' : 'Enter a question or try the example above.') : 'Choose a demo employee to get started.'}</p>}
            {hits?.length === 0 && <p className="notice">No matching documents are available for this search.</p>}
            {!!hits?.length && <><p className="count">{hits.length} {hits.length === 1 ? 'document' : 'documents'}</p>{hits.map(hit =>
              <article className="card" key={hit.id}>
                <h3><a href={sourceLink(hit.id)} onClick={event => openSource(event, hit.id)}>{hit.title}</a></h3>
                <Metadata document={hit} />
                <p>{hit.snippet.split(/(⟦[^⟧]*⟧)/).map((part, index) => part.startsWith('⟦') && part.endsWith('⟧')
                  ? <mark key={index}>{part.slice(1, -1)}</mark> : part)}</p>
              </article>)}</>}
            {answer && <article className="card">
              {answer.claims.length === 0 && <p>I couldn’t find enough information in the documents you can access.</p>}
              {answer.claims.map(({text, source}, index) => <div className="claim" key={source.passageId + index}>
                <p>{text}{' '}<a className="citation" href={sourceLink(source.id, source.passageId)}
                  aria-label={`Citation ${index + 1}, ${source.title}`}
                  onClick={event => openSource(event, source.id, source.passageId)}>[{index + 1}] {source.title}</a></p>
              </div>)}
            </article>}
          </div>
        </section>
        {sourceId && <aside tabIndex={-1} ref={preview} className="preview" aria-label="Source document">
          <div className="preview-heading"><h2>Source document</h2><button onClick={closeSource}>Close</button></div>
          {sourceId && !employee && <p className="muted">Sign in to open this source.</p>}
          {sourceId && employee && !source && !sourceError && <p role="status">Opening source…</p>}
          {sourceId && sourceError && <p role="alert">{sourceError}</p>}
          {sourceId && source?.id === sourceId && <><h3>{source.title}</h3><Metadata document={source} />
            {source.passages.map(passage => <p key={passage.id} ref={passage.id === passageId ? selectedPassage : null}>
              {passage.id === passageId ? <mark>{passage.excerpt}</mark> : passage.excerpt}
            </p>)}</>}
        </aside>}
      </div>
      <footer>Alder Bank · Fictional policies and employee accounts</footer>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
