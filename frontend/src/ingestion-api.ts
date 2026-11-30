export type Version = { version_id: string; revision_label: string; sha256: string; status: string; job_id: string }
export type DocumentRecord = { document_id: string; title: string; manufacturer: string; family_name: string; kind: string; versions: Version[] }
export type Job = { job_id: string; version_id: string; status: string; stage: string; progress: number; safe_error: string | null; retryable: boolean }
export type Region = { region_id: string; kind: string; bbox: number[]; text: string; review_status: string }
export type Page = { version_id: string; page_number: number; page_count: number; width_pt: number; height_pt: number; rotation: number; image_url: string; regions: Region[] }
const errors: Record<number, string> = { 409: 'This attempt conflicts with an existing upload or job. Refresh before starting a new attempt.', 413: 'PDF exceeds the upload limits (25 MB or 200 pages).', 415: 'Choose a valid, unencrypted PDF.', 422: 'Check the document metadata and rights information.', 404: 'This evidence is not available yet. Refresh after processing.', 503: 'The service is temporarily unavailable. You can retry safely.' }
export class ApiError extends Error {
  constructor(public status: number) { super(errors[status] ?? (status === 0 || status === 502 || status === 504 ? 'Cannot reach the API. Check the connection and retry.' : 'Unexpected API response. Check the backend and retry.')) }
}
export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(15000)
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout
  try {
    const response = await fetch('/api' + path, { ...options, signal, cache: 'no-store' })
    if (!response.ok) throw new ApiError(response.status)
    return await response.json() as T
  } catch (error) { if (error instanceof ApiError) throw error; throw new ApiError(0) }
}
export const fieldLabels: Record<string, string> = { manufacturer: 'Manufacturer', family_name: 'Part family', publisher_document_id: 'Publisher document ID', title: 'Document title', revision_label: 'Revision label', source_url: 'Source URL', terms_url: 'Terms URL', review_by: 'Human reviewer', permitted_uses: 'Permitted local uses' }
export function metadataFrom(fields: Record<string, string>, confirmed: boolean) {
  if (!confirmed) throw new Error('Please confirm rights approval for local use.')
  for (const [key, label] of Object.entries(fieldLabels)) {
    if (!fields[key]?.trim() || fields[key].length > 2000) throw new Error(`${label} is required and must be at most 2,000 characters.`)
  }
  for (const key of ['source_url', 'terms_url']) {
    let url: URL
    try { url = new URL(fields[key]) } catch { throw new Error(`${fieldLabels[key]} must be an HTTP(S) URL.`) }
    if (!['https:', 'http:'].includes(url.protocol)) throw new Error(`${fieldLabels[key]} must be an HTTP(S) URL.`)
  }
  if (!['datasheet', 'manual', 'erratum'].includes(fields.kind)) throw new Error('Choose a document kind.')
  return { ...Object.fromEntries(Object.entries(fields).filter(([, value]) => value.trim()).map(([key, value]) => [key, value.trim()])), rights_status: 'approved_local', retrieved_at: new Date().toISOString() }
}
export async function upload(file: File, metadata: ReturnType<typeof metadataFrom>, key: string, signal?: AbortSignal) {
  const body = new FormData()
  body.append('file', file); body.append('metadata', JSON.stringify(metadata))
  const result = await request<{ document_id: string; version_id: string; job_id: string; status: string }>('/v1/documents', { method: 'POST', headers: { 'Idempotency-Key': key }, body, signal })
  if (!result || ![result.document_id, result.version_id, result.job_id, result.status].every(value => typeof value === 'string' && value.length > 0)) throw new ApiError(500)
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
