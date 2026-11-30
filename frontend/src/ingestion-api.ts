export type Version = { version_id: string; revision_label: string; sha256: string; status: string; job_id: string }
export type DocumentRecord = { document_id: string; title: string; manufacturer: string; family_name: string; kind: string; versions: Version[] }
export type Job = { job_id: string; version_id: string; status: string; stage: string; progress: number; safe_error: string | null; retryable: boolean }
export type Region = { region_id: string; kind: string; bbox: number[]; text: string; review_status: string }
export type Page = { version_id: string; page_number: number; page_count: number; width_pt: number; height_pt: number; rotation: number; image_url: string; regions: Region[] }
const errors: Record<number, string> = { 409: 'This attempt conflicts with an existing upload or job. Refresh before starting a new attempt.', 413: 'PDF exceeds the upload limits (25 MB or 200 pages).', 415: 'Choose a valid, unencrypted PDF.', 422: 'Check the document metadata and rights information.', 404: 'This evidence is not available yet. Refresh after processing.', 503: 'The service is temporarily unavailable. You can retry safely.' }
export class ApiError extends Error {
  constructor(public status: number) { super(errors[status] ?? (status === 0 || status === 502 || status === 504 ? 'Cannot reach the API. Check the connection and retry.' : 'Unexpected API response. Check the backend and retry.')) }
}
type RecordValue = Record<string, unknown>
const record = (value: unknown): value is RecordValue => !!value && typeof value === 'object' && !Array.isArray(value)
const string = (value: unknown): value is string => typeof value === 'string'
const nonempty = (value: unknown): value is string => string(value) && value.trim().length > 0
const id = (value: unknown): value is string => string(value) && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
const status = (value: unknown) => string(value) && ['queued', 'running', 'needs_review', 'succeeded', 'failed', 'cancelled'].includes(value)
const positive = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value > 0
const integer = (value: unknown): value is number => positive(value) && Number.isSafeInteger(value)
const versionShape = (value: unknown): value is Version => record(value) && id(value.version_id) && id(value.job_id) && nonempty(value.revision_label) && string(value.sha256) && /^[0-9a-f]{64}$/i.test(value.sha256) && status(value.status)
const documentShape = (value: unknown): value is DocumentRecord => record(value) && id(value.document_id) && ['title', 'manufacturer', 'family_name'].every(key => nonempty(value[key])) && ['datasheet', 'manual', 'erratum'].includes(value.kind as string) && Array.isArray(value.versions) && value.versions.every(versionShape)
const jobShape = (value: unknown): value is Job => record(value) && id(value.job_id) && id(value.version_id) && status(value.status) && string(value.stage) && typeof value.progress === 'number' && Number.isFinite(value.progress) && value.progress >= 0 && value.progress <= 1 && (value.safe_error === null || string(value.safe_error)) && typeof value.retryable === 'boolean'
const regionShape = (value: unknown): value is Region => {
  if (!record(value) || !id(value.region_id) || !nonempty(value.kind) || !string(value.text) || !nonempty(value.review_status) || !Array.isArray(value.bbox)) return false
  try { regionStyle(value.bbox); return true } catch { return false }
}
function validated<T>(value: unknown, guard: (value: unknown) => value is T): T {
  if (!guard(value)) throw new ApiError(500)
  return value
}
export const parseDocuments = (value: unknown) => validated(value, (v): v is { items: DocumentRecord[]; next_cursor: string | null } => record(v) && Array.isArray(v.items) && v.items.every(documentShape) && (v.next_cursor === null || nonempty(v.next_cursor)))
export const parseVersions = (value: unknown) => validated(value, (v): v is { items: Version[] } => record(v) && Array.isArray(v.items) && v.items.every(versionShape))
export const parseJob = (value: unknown) => validated(value, jobShape)
export const parsePage = (value: unknown) => validated(value, (v): v is Page => {
  if (!record(v) || !id(v.version_id) || !integer(v.page_number) || !integer(v.page_count) || v.page_number > v.page_count || !positive(v.width_pt) || !positive(v.height_pt) || ![0, 90, 180, 270].includes(v.rotation as number) || !string(v.image_url) || !Array.isArray(v.regions) || !v.regions.every(regionShape)) return false
  try { imagePath(v.image_url); return true } catch { return false }
})
export async function request<T>(path: string, options: RequestInit = {}, parse?: (value: unknown) => T): Promise<T> {
  const deadline = new AbortController()
  const timer = window.setTimeout(() => deadline.abort(), 15000)
  const signal = options.signal ? AbortSignal.any([options.signal, deadline.signal]) : deadline.signal
  try {
    const response = await fetch('/api' + path, { ...options, signal, cache: 'no-store' })
    if (!response.ok) throw new ApiError(response.status)
    let value: unknown
    try { value = await response.json() } catch { if (signal.aborted) throw new ApiError(0); throw new ApiError(500) }
    return parse ? parse(value) : value as T
  } catch (error) { if (error instanceof ApiError) throw error; throw new ApiError(0) }
  finally { window.clearTimeout(timer) }
}
export const fieldLabels: Record<string, string> = { manufacturer: 'Manufacturer', family_name: 'Part family', publisher_document_id: 'Publisher document ID', title: 'Document title', revision_label: 'Revision label', source_url: 'Source URL', terms_url: 'Terms URL', review_by: 'Human reviewer', permitted_uses: 'Permitted local uses' }
export const metadataLimit = (key: string) => key === 'source_url' || key === 'terms_url' ? 2048 : 500
export function metadataFrom(fields: Record<string, string>, confirmed: boolean) {
  if (!confirmed) throw new Error('Please confirm rights approval for local use.')
  for (const [key, label] of Object.entries(fieldLabels)) {
    const value = fields[key]?.trim()
    if (!value || Array.from(value).length > metadataLimit(key)) throw new Error(`${label} is required and must be at most ${metadataLimit(key)} characters.`)
  }
  for (const key of ['source_url', 'terms_url']) {
    let url: URL
    try { url = new URL(fields[key]) } catch { throw new Error(`${fieldLabels[key]} must be an HTTP(S) URL.`) }
    if (!['https:', 'http:'].includes(url.protocol)) throw new Error(`${fieldLabels[key]} must be an HTTP(S) URL.`)
    if (url.username || url.password) throw new Error(`${fieldLabels[key]} must not contain credentials.`)
    if (url.href.length > 2048) throw new Error(`${fieldLabels[key]} must be at most 2048 characters after URL normalization.`)
  }
  if (!['datasheet', 'manual', 'erratum'].includes(fields.kind)) throw new Error('Choose a document kind.')
  return { ...Object.fromEntries(Object.entries(fields).filter(([, value]) => value.trim()).map(([key, value]) => [key, value.trim()])), rights_status: 'approved_local', retrieved_at: new Date().toISOString() }
}
export async function upload(file: File, metadata: ReturnType<typeof metadataFrom>, key: string, signal?: AbortSignal) {
  const body = new FormData()
  body.append('file', file); body.append('metadata', JSON.stringify(metadata))
  const result = await request<{ document_id: string; version_id: string; job_id: string; status: string }>('/v1/documents', { method: 'POST', headers: { 'Idempotency-Key': key }, body, signal })
  if (!record(result) || ![result.document_id, result.version_id, result.job_id].every(id) || !status(result.status)) throw new ApiError(500)
  return result
}
export function regionStyle(bbox: number[]) {
  if (bbox.length !== 4 || bbox.some(n => !Number.isFinite(n) || n < 0 || n > 1) || bbox[2] <= bbox[0] || bbox[3] <= bbox[1]) throw new Error('Invalid region coordinates')
  return { left: `${bbox[0] * 100}%`, top: `${bbox[1] * 100}%`, width: `${(bbox[2] - bbox[0]) * 100}%`, height: `${(bbox[3] - bbox[1]) * 100}%` }
}
export function imagePath(path: string) {
  if (!/^\/v1\/[A-Za-z0-9_./-]+$/.test(path) || path.split('/').includes('..')) throw new Error('Invalid page image path')
  return '/api' + path
}
