import { useEffect, useState } from 'react'

type Checks = { database: 'ok' | 'error'; queue: 'ok' | 'error' }
type State = { kind: 'checking' | 'ready' | 'degraded' | 'offline' | 'invalid'; checks?: Checks; checkedAt?: Date }
const messages = {
  checking: ['Checking dependencies', 'Connecting to your local API and checking its dependencies.'],
  ready: ['Dependencies ready', 'The API reports that the database and queue are available. Product workflows are still pending.'],
  degraded: ['Dependencies need attention', 'The API is reachable, but a dependency is unavailable. Start or restore the affected service, then retry.'],
  offline: ['Cannot reach the API', 'The connection failed or timed out. Start the local backend, check your connection, then retry.'],
  invalid: ['Unexpected API response', 'The server did not return a valid readiness report. Check the backend and proxy setup, then retry.'],
} as const

function parseChecks(value: unknown, status: number): Checks | null {
  if (!value || typeof value !== 'object' || !('checks' in value) || !('status' in value)) return null
  const checks = value.checks
  if (!checks || typeof checks !== 'object' || !('database' in checks) || !('queue' in checks)) return null
  if ((checks.database !== 'ok' && checks.database !== 'error') || (checks.queue !== 'ok' && checks.queue !== 'error')) return null
  const ready = checks.database === 'ok' && checks.queue === 'ok'
  if (status === 200 && value.status === 'ready' && ready || status === 503 && value.status === 'not_ready' && !ready) {
    return { database: checks.database, queue: checks.queue }
  }
  return null
}

export default function App() {
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<State>({ kind: 'checking' })
  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const timeout = window.setTimeout(() => controller.abort(), 8000)
    async function check() {
      try {
        const response = await fetch('/api/health/ready', { signal: controller.signal, cache: 'no-store' })
        if (response.status === 502 || response.status === 504) {
          if (active) setState({ kind: 'offline', checkedAt: new Date() })
          return
        }
        let value: unknown
        try { value = await response.json() } catch {
          if (controller.signal.aborted) throw new Error('aborted')
          if (active) setState({ kind: 'invalid', checkedAt: new Date() })
          return
        }
        const checks = parseChecks(value, response.status)
        if (active) setState({ kind: checks ? (response.status === 200 ? 'ready' : 'degraded') : 'invalid', checks: checks ?? undefined, checkedAt: new Date() })
      } catch {
        if (active) setState({ kind: 'offline', checkedAt: new Date() })
      } finally { window.clearTimeout(timeout) }
    }
    void check()
    return () => { active = false; controller.abort(); window.clearTimeout(timeout) }
  }, [attempt])
  const pending = state.kind === 'checking'
  const retry = () => { setState({ kind: 'checking' }); setAttempt(value => value + 1) }

  return <>
    <a className="skip-link" href="#workspace">Skip to workspace</a>
    <header className="site-header">
      <a className="brand" href="#workspace" aria-label="Errata workspace"><span className="brand-mark" aria-hidden="true">e.</span>errata<span className="brand-divider" /> <span className="brand-context">Evidence workspace</span></a>
      <span className="local-tag"><span aria-hidden="true">◉</span> Local development</span>
    </header>
    <main id="workspace" tabIndex={-1}>
      <div className="intro"><p className="eyebrow">FOUNDATION / 01</p><h1>Start with the evidence.</h1><p className="lede">A workspace for technical answers you can trace back to their source.<br className="desktop-break" /> First, connect the local services that will support it.</p></div>
      <section className={`status-panel ${state.kind}`} aria-labelledby="status-heading">
        <div className="section-label"><span className="section-number">01</span><span>WORKSPACE STATUS</span><span className="live-label">Live API check</span></div>
        <div className="status-main">
          <div className="status-copy" role="status" aria-live="polite" aria-atomic="true">
            <h2 id="status-heading"><span className="status-dot" aria-hidden="true" />{messages[state.kind][0]}</h2>
            <p>{messages[state.kind][1]}</p>
            <div className="checks">
              {(['database', 'queue'] as const).map(name => <span className={`check ${state.checks?.[name] ?? 'unknown'}`} key={name}><span aria-hidden="true">{state.checks?.[name] === 'ok' ? '✓' : state.checks?.[name] === 'error' ? '!' : '–'}</span> {name === 'database' ? 'Database' : 'Queue'} {state.checks?.[name] === 'ok' ? 'ready' : state.checks?.[name] === 'error' ? 'unavailable' : 'not verified'}</span>)}
            </div>
          </div>
          <div className="status-actions"><button onClick={retry} disabled={pending}><span aria-hidden="true">↻</span> {pending ? 'Checking…' : state.kind === 'ready' ? 'Refresh status' : 'Retry connection'}</button><span className="checked-time">{state.checkedAt ? `Checked ${state.checkedAt.toLocaleTimeString()}` : 'Waiting for a response'}</span></div>
        </div>
        <details className="setup"><summary>Local startup checklist</summary><ol><li>Start the database and queue using the backend setup guide.</li><li>Start the API on <code>127.0.0.1:8000</code> with its database and queue configuration.</li><li>Keep this frontend running on <code>127.0.0.1:5173</code>, then refresh status.</li></ol><p>Setup commands: <code>docs/FOUNDATION_BACKEND.md</code> and <code>docs/FOUNDATION_FRONTEND.md</code> in the repository. No frontend keys are needed.</p></details>
      </section>
      <div className="workspace-grid">
        <section className="pending-panel" aria-labelledby="documents-heading"><div className="section-label"><span className="section-number">02</span><span>DOCUMENTS</span><span className="pending-tag">Ingestion pending</span></div><div className="empty-icon" aria-hidden="true">▤</div><h2 id="documents-heading">Your sources belong here.</h2><p>Document ingestion is not implemented yet. Upload validation, immutable revisions and processing status are the next foundation steps.</p><div className="panel-foot">No documents available in this foundation.</div></section>
        <section className="pending-panel" aria-labelledby="evidence-heading"><div className="section-label"><span className="section-number">03</span><span>EVIDENCE</span><span className="pending-tag">Evidence pending</span></div><div className="empty-icon" aria-hidden="true">⌖</div><h2 id="evidence-heading">Every claim needs a source.</h2><p>Answers and cited page regions will appear here once ingestion and retrieval are implemented. No evidence has been loaded.</p><div className="panel-foot">Question answering is not available yet.</div></section>
      </div>
      <footer><span>Built around provenance, conditions and revision identity.</span><span>Phase 1 · Local foundation</span></footer>
    </main>
  </>
}
