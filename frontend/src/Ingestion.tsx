import { useEffect, useRef, useState } from 'react'
import { ApiError, parseDocuments, parseVersions, parseJob, parsePage, metadataLimit, fieldLabels, imagePath, metadataFrom, regionStyle, request, upload } from './ingestion-api'
import type { DocumentRecord, Job, Page, Version } from './ingestion-api'

const message = (error: unknown) => error instanceof Error ? error.message : 'The request could not be completed.'
const terminal = new Set(['succeeded', 'needs_review', 'failed', 'cancelled'])

function UploadForm({ onUploaded }: { onUploaded: (result: Awaited<ReturnType<typeof upload>>) => void }) {
  const [fields, setFields] = useState<Record<string, string>>({ kind: 'datasheet' })
  const [file, setFile] = useState<File>()
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [canRetry, setCanRetry] = useState(false)
  const [success, setSuccess] = useState(false)
  const attempt = useRef<{ file: File; metadata: ReturnType<typeof metadataFrom>; key: string } | null>(null)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  function changed() { attempt.current = null; setCanRetry(false); setSuccess(false); setError('') }
  async function submit() {
    if (busy) return
    setError(''); setCanRetry(false)
    try {
      if (!attempt.current) {
        if (!file || !file.name.toLowerCase().endsWith('.pdf') || (file.type && file.type !== 'application/pdf')) throw new Error('Choose a PDF file.')
        if (file.size === 0 || file.size > 25_000_000) throw new Error('Choose a nonempty PDF no larger than 25,000,000 bytes.')
        attempt.current = { file, metadata: metadataFrom(fields, confirmed), key: crypto.randomUUID() }
      }
      setBusy(true)
      controller.current = new AbortController()
      const result = await upload(attempt.current.file, attempt.current.metadata, attempt.current.key, controller.current.signal)
      if (!controller.current.signal.aborted) { setSuccess(true); onUploaded(result) }
    } catch (err) {
      if (!controller.current?.signal.aborted) {
        setError(message(err)); setCanRetry(err instanceof ApiError && [0, 502, 503, 504].includes(err.status))
      }
    } finally { setBusy(false) }
  }
  return <details className="upload-panel">
    <summary>Add a PDF</summary>
    <p>Local use only · up to 25 MB / 200 pages. Public access does not establish permission. The server validates the PDF and rights metadata.</p>
    <form onSubmit={event => { event.preventDefault(); void submit() }}>
      <fieldset disabled={busy || success}>
        <label className="wide">PDF file<input type="file" accept=".pdf,application/pdf" required onChange={event => { changed(); setFile(event.target.files?.[0]) }} /></label>
        {Object.entries(fieldLabels).map(([key, label]) => <label key={key}>{label}<input required maxLength={metadataLimit(key)} type={key.endsWith('_url') ? 'url' : 'text'} value={fields[key] ?? ''} onChange={event => { changed(); setFields({ ...fields, [key]: event.target.value }) }} /></label>)}
        <label>Document kind<select value={fields.kind} onChange={event => { changed(); setFields({ ...fields, kind: event.target.value }) }}><option value="datasheet">Datasheet</option><option value="manual">Manual</option><option value="erratum">Erratum</option></select></label>
        <label>Publication date (optional)<input type="date" value={fields.published_at ?? ''} onChange={event => { changed(); setFields({ ...fields, published_at: event.target.value }) }} /></label>
        <label className="rights wide"><input type="checkbox" checked={confirmed} required onChange={event => { changed(); setConfirmed(event.target.checked) }} />I confirm that the named human reviewer approved the stated local uses under the linked terms.</label>
      </fieldset>
      {error && <p role="alert" className="error-note">{error}</p>}
      {success ? <div role="status"><p>Upload accepted. Duplicate content resolves to its existing immutable revision.</p><button type="button" onClick={() => { changed(); setConfirmed(false) }}>Start another upload</button></div> : <button disabled={busy} type="submit">{busy ? 'Uploading…' : canRetry ? 'Retry same upload' : 'Upload approved PDF'}</button>}
    </form>
  </details>
}

function JobStatus({ version, onReady }: { version: Version; onReady: () => void }) {
  const [job, setJob] = useState<Job>()
  const [error, setError] = useState('')
  const [cycle, setCycle] = useState(0)
  const [retrying, setRetrying] = useState(false)
  const retryController = useRef<AbortController | null>(null)
  const readyCallback = useRef(onReady)
  readyCallback.current = onReady
  useEffect(() => () => retryController.current?.abort(), [])
  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let polls = 0
    setError(''); setJob(undefined)
    async function poll() {
      try {
        const value = await request<Job>(`/v1/jobs/${encodeURIComponent(version.job_id)}`, { signal: controller.signal }, parseJob)
        if (controller.signal.aborted) return
        if (value.version_id !== version.version_id || value.job_id !== version.job_id || !['queued', 'running', ...terminal].includes(value.status) || !Number.isFinite(value.progress) || value.progress < 0 || value.progress > 1) throw new ApiError(500)
        setJob(value)
        if (terminal.has(value.status)) { if (['succeeded', 'needs_review'].includes(value.status)) readyCallback.current(); return }
        if (++polls >= 150) { setError('Automatic checks paused after five minutes. Refresh job status to continue.'); return }
        timer = window.setTimeout(() => void poll(), 2000)
      } catch (err) { if (!controller.signal.aborted) setError(message(err)) }
    }
    void poll()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [version.job_id, version.version_id, cycle])
  async function retry() {
    setRetrying(true); setError(''); retryController.current = new AbortController()
    try {
      await request<Job>(`/v1/jobs/${encodeURIComponent(version.job_id)}/retry`, { method: 'POST', signal: retryController.current.signal }, parseJob)
      if (!retryController.current.signal.aborted) setCycle(value => value + 1)
    } catch (err) { if (!retryController.current.signal.aborted) setError(message(err)) }
    finally { setRetrying(false) }
  }
  return <section className="job-panel" aria-label="Processing job">
    <div role="status">{job ? <><strong>{job.status.replace('_', ' ')}</strong> · {job.stage}<progress aria-label="Processing progress" value={job.progress} max={1} />{Math.round(job.progress * 100)}%</> : 'Checking job…'}</div>
    {job?.safe_error && <p>{job.safe_error}</p>}
    {error && <p role="alert" className="error-note">{error}</p>}
    <div className="button-row">{job?.status === 'failed' && job.retryable && <button disabled={retrying} onClick={() => void retry()}>{retrying ? 'Retrying…' : 'Retry processing'}</button>}
    <button className="secondary" disabled={retrying} onClick={() => setCycle(value => value + 1)}>Refresh job status</button></div>
  </section>
}

function PageViewer({ version, refresh }: { version: Version; refresh: number }) {
  const [number, setNumber] = useState(1)
  const [page, setPage] = useState<Page>()
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [selected, setSelected] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPage(undefined); setError(''); setLoaded(false); setSelected('')
    void request<Page>(`/v1/versions/${encodeURIComponent(version.version_id)}/pages/${number}`, { signal: controller.signal }, parsePage).then(value => {
      if (controller.signal.aborted) return
      if (value.version_id !== version.version_id || value.page_number !== number || !Number.isInteger(value.page_count) || value.page_count < number || value.width_pt <= 0 || value.height_pt <= 0 || !Array.isArray(value.regions)) throw new ApiError(500)
      imagePath(value.image_url)
      value.regions.forEach(region => regionStyle(region.bbox))
      setPage(value)
    }).catch(err => { if (!controller.signal.aborted) setError(err instanceof ApiError ? err.message : 'The page response is invalid. Refresh to try again.') })
    return () => controller.abort()
  }, [version.version_id, number, refresh, attempt])
  return <div className="page-viewer">
    <div className="page-toolbar"><button className="secondary" disabled={number <= 1} onClick={() => setNumber(value => value - 1)}>Previous page</button><span>Page {number}{page ? ` of ${page.page_count}` : ''}</span><button className="secondary" disabled={!page || number >= page.page_count} onClick={() => setNumber(value => value + 1)}>Next page</button></div>
    <p className="muted">Extraction is unreviewed unless explicitly marked otherwise. Selecting a region shows its extracted text; it is not an answer.</p>
    {error && <p role="alert" className="error-note">{error}</p>}
    <button className="secondary" onClick={() => setAttempt(value => value + 1)}>Refresh page</button>
    {!page && !error && <p role="status">Loading page…</p>}
    {page && <>
      <div className="page-image">
        <img key={`${page.version_id}-${number}-${attempt}-${refresh}`} src={imagePath(page.image_url)} alt={`Page ${number}, revision ${version.revision_label}`} onLoad={() => setLoaded(true)} onError={() => { setLoaded(false); setError('Page image unavailable. Refresh page to retry.') }} />
        {loaded && page.regions.map((region, index) => <button key={region.region_id} className={`region-overlay ${selected === region.region_id ? 'selected' : ''}`} style={regionStyle(region.bbox)} aria-label={`Highlight region ${index + 1}`} aria-pressed={selected === region.region_id} onClick={() => setSelected(region.region_id)} />)}
      </div>
      <div className="region-list" aria-label="Extracted regions">{page.regions.length === 0 && <p>No text regions extracted on this page.</p>}{page.regions.map((region, index) => <div key={region.region_id} className={selected === region.region_id ? 'selected' : ''}><button className="secondary" aria-pressed={selected === region.region_id} onClick={() => setSelected(region.region_id)}>{index + 1} · {region.kind} · {region.review_status}</button><p>{region.text}</p></div>)}</div>
    </>}
  </div>
}

export default function Ingestion() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [requestedCursor, setRequestedCursor] = useState<string | null>(null)
  const [reload, setReload] = useState(0)
  const [listAttempt, setListAttempt] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [versionId, setVersionId] = useState('')
  const [versions, setVersions] = useState<Version[]>([])
  const [versionError, setVersionError] = useState('')
  const [pageRefresh, setPageRefresh] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    void request<{ items: DocumentRecord[]; next_cursor: string | null }>(`/v1/documents?limit=20${requestedCursor ? `&cursor=${encodeURIComponent(requestedCursor)}` : ''}`, { signal: controller.signal }, parseDocuments).then(value => {
      if (controller.signal.aborted) return
      if (!Array.isArray(value.items) || value.items.some(item => !Array.isArray(item.versions))) throw new ApiError(500)
      setDocuments(current => requestedCursor ? [...current, ...value.items.filter(item => !current.some(existing => existing.document_id === item.document_id))] : value.items)
      setCursor(value.next_cursor)
    }).catch(err => { if (!controller.signal.aborted) setError(message(err)) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [reload, requestedCursor, listAttempt])
  useEffect(() => {
    setVersions([]); setVersionError('')
    if (!documentId) return
    const controller = new AbortController()
    void request<{ items: Version[] }>(`/v1/documents/${encodeURIComponent(documentId)}/versions`, { signal: controller.signal }, parseVersions).then(value => {
      if (controller.signal.aborted) return
      if (!Array.isArray(value.items)) throw new ApiError(500)
      setVersions(value.items)
      setVersionId(current => value.items.some(item => item.version_id === current) ? current : value.items[0]?.version_id ?? '')
    }).catch(err => { if (!controller.signal.aborted) setVersionError(message(err)) })
    return () => controller.abort()
  }, [documentId, reload])
  const version = versions.find(item => item.version_id === versionId)
  function refresh() { setRequestedCursor(null); setReload(value => value + 1) }
  return <>
    <UploadForm onUploaded={result => { setDocumentId(result.document_id); setVersionId(result.version_id); refresh() }} />
    <div className="workspace-grid ingestion-grid">
      <section className="source-panel" aria-labelledby="documents-heading"><div className="section-label"><span className="section-number">02</span>DOCUMENTS</div><h2 id="documents-heading">Source library</h2><p className="muted">Choose a document and its immutable revision.</p>
        {error && <p role="alert" className="error-note">{error}</p>}{loading && <p role="status">Loading documents…</p>}
        {!loading && !error && !documents.length && <p>No documents yet. Add an approved PDF to begin.</p>}
        <div className="document-list">{documents.map(item => <button className="secondary" aria-pressed={documentId === item.document_id} key={item.document_id} onClick={() => { setDocumentId(item.document_id); setVersionId(item.versions[0]?.version_id ?? '') }}><strong>{item.title}</strong><small>{item.manufacturer} · {item.family_name} · {item.kind}</small></button>)}</div>
        <div className="button-row"><button className="secondary" disabled={loading} onClick={refresh}>Reload documents</button>{cursor && <button disabled={loading} onClick={() => { setRequestedCursor(cursor); setListAttempt(value => value + 1) }}>Load more documents</button>}</div>
      </section>
      <section className="evidence-panel" aria-labelledby="evidence-heading"><div className="section-label"><span className="section-number">03</span>EVIDENCE</div><h2 id="evidence-heading">Inspect the source.</h2>
        {versionError && <p role="alert" className="error-note">{versionError} Use Reload documents to retry.</p>}
        {version ? <><label>Document revision<select value={versionId} onChange={event => setVersionId(event.target.value)}>{versions.map(item => <option key={item.version_id} value={item.version_id}>{item.revision_label} · {item.version_id.slice(0, 8)}</option>)}</select></label><div className="revision-label"><strong>{version.revision_label}</strong><code>Revision ID: {version.version_id}</code><code>SHA-256: {version.sha256}</code></div><JobStatus key={`job-${version.version_id}`} version={version} onReady={() => setPageRefresh(value => value + 1)} /><PageViewer key={`page-${version.version_id}`} version={version} refresh={pageRefresh} /></> : <p>Select a revision to inspect its rendered pages, processing status and extracted text regions.</p>}
        <p className="panel-foot">Question answering is not available yet.</p>
      </section>
    </div>
  </>
}
