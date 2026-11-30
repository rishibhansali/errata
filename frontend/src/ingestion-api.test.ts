import { describe, expect, it, vi } from 'vitest'
import { metadataFrom, upload, request, regionStyle, imagePath, parseDocuments, parseVersions, parseJob, parsePage } from './ingestion-api'

export const fields = { manufacturer: 'Example', family_name: 'A', publisher_document_id: 'D1', title: 'Synthetic document', kind: 'datasheet', revision_label: 'R1', source_url: 'https://example.com/source', terms_url: 'https://example.com/terms', review_by: 'Test reviewer', permitted_uses: 'Local testing' }
describe('ingestion contract', () => {
  it.each(['manufacturer', 'family_name', 'publisher_document_id', 'title', 'revision_label', 'review_by', 'permitted_uses'])('enforces trimmed 1–500 character boundaries for %s', key => {
    for (const length of [1, 499, 500]) expect(metadataFrom({ ...fields, [key]: `  ${'x'.repeat(length)}  ` }, true)).toMatchObject({ [key]: 'x'.repeat(length) })
    expect(() => metadataFrom({ ...fields, [key]: 'x'.repeat(501) }, true)).toThrow(/500/)
    expect(() => metadataFrom({ ...fields, [key]: '   ' }, true)).toThrow()
  })
  it.each(['source_url', 'terms_url'])('enforces the 2048 character URL boundary for %s', key => {
    const prefix = 'https://example.com/'
    for (const length of [2047, 2048]) {
      const value = prefix + 'x'.repeat(length - prefix.length)
      expect(metadataFrom({ ...fields, [key]: ` ${value} ` }, true)).toMatchObject({ [key]: value })
    }
    expect(() => metadataFrom({ ...fields, [key]: prefix + 'x'.repeat(2049 - prefix.length) }, true)).toThrow(/2048/)
  })
  it.each(['https://user@example.com/', 'https://user:secret@example.com/', 'https://:secret@example.com/', 'https://%75ser@example.com/'])('rejects URL credentials in %s', url => {
    for (const key of ['source_url', 'terms_url']) expect(() => metadataFrom({ ...fields, [key]: url }, true)).toThrow(/credentials/i)
  })
  it('requires explicit human rights confirmation and reviewer', () => {
    expect(() => metadataFrom(fields, false)).toThrow(/confirm/i)
    expect(() => metadataFrom({ ...fields, review_by: ' ' }, true)).toThrow(/review/i)
    expect(metadataFrom(fields, true)).toMatchObject({ rights_status: 'approved_local', review_by: 'Test reviewer' })
  })
  it('validates metadata URLs and bounded required strings', () => {
    expect(() => metadataFrom({ ...fields, source_url: 'file:///private' }, true)).toThrow()
    expect(() => metadataFrom({ ...fields, title: 'x'.repeat(2001) }, true)).toThrow()
  })
  it.each([200, 202])('uploads multipart metadata and preserves the retry key (%s)', async status => {
    const fetcher = vi.fn().mockImplementation(async () => new Response(JSON.stringify({ document_id: '11111111-1111-4111-8111-111111111111', version_id: '22222222-2222-4222-8222-222222222222', job_id: '44444444-4444-4444-8444-444444444444', status: 'queued' }), { status }))
    vi.stubGlobal('fetch', fetcher)
    const file = new File(['%PDF-test'], 'test.pdf', { type: 'application/pdf' })
    const metadata = metadataFrom(fields, true)
    await upload(file, metadata, 'same-key')
    await upload(file, metadata, 'same-key')
    for (const [url, options] of fetcher.mock.calls) {
      expect(url).toBe('/api/v1/documents')
      expect(options.headers).toEqual({ 'Idempotency-Key': 'same-key' })
      expect(JSON.parse(options.body.get('metadata'))).toEqual(metadata)
      expect(options.body.get('file').name).toBe('test.pdf')
    }
  })
  it.each([409, 413, 415, 422, 503])('reports a safe actionable error for %s', async status => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { message: 'private exception' } }), { status })))
    await expect(request('/v1/documents')).rejects.toMatchObject({ status })
    await expect(request('/v1/documents')).rejects.not.toThrow('private exception')
  })
  it('maps already rotation-corrected coordinates without rotating again', () => {
    expect(regionStyle([.1, .2, .6, .4])).toEqual({ left: '10%', top: '20%', width: '50%', height: '20%' })
    expect(() => regionStyle([.5, 0, .1, 1])).toThrow()
    expect(imagePath('/v1/versions/v/image')).toBe('/api/v1/versions/v/image')
    expect(() => imagePath('https://example.com/image')).toThrow()
    expect(() => imagePath('/v1/../../secret')).toThrow()
  })
  it('rejects malformed successful uploads instead of reporting acceptance', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ secret: 'not a receipt' }))))
    await expect(upload(new File(['%PDF'], 'test.pdf'), metadataFrom(fields, true), 'key')).rejects.toThrow('Unexpected API response')
  })
})

it('aborts a hung request at its deadline and clears completed request timers', async () => {
  vi.useFakeTimers()
  let signal: AbortSignal | undefined
  vi.stubGlobal('fetch', vi.fn((_url, options) => new Promise((_resolve, reject) => {
    signal = options.signal
    signal!.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
  })))
  const outcome = request('/v1/documents').catch(error => error)
  await vi.advanceTimersByTimeAsync(14999)
  expect(signal!.aborted).toBe(false)
  await vi.advanceTimersByTimeAsync(1)
  expect(signal!.aborted).toBe(true)
  expect(await outcome).toMatchObject({ status: 0 })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}')))
  await request('/v1/documents')
  expect(vi.getTimerCount()).toBe(0)
})

const uuid = '11111111-1111-4111-8111-111111111111'
const validVersion = { version_id: uuid, job_id: uuid, revision_label: 'A', sha256: 'a'.repeat(64), status: 'queued' }
const validJob = { job_id: uuid, version_id: uuid, status: 'running', stage: 'render', progress: .5, safe_error: null, retryable: false }
const validRegion = { region_id: uuid, kind: 'text', bbox: [0, 0, 1, 1], text: '', review_status: 'unreviewed' }
const validPage = { version_id: uuid, page_number: 1, page_count: 2, width_pt: 600, height_pt: 800, rotation: 90, image_url: '/v1/image', regions: [validRegion] }
const validDocument = { document_id: uuid, title: 'Title', manufacturer: 'Maker', family_name: 'Family', kind: 'manual', versions: [validVersion] }
it.each([
  ...['document_id', 'title', 'manufacturer', 'family_name', 'kind'].map(key => ['document ' + key, () => parseDocuments({ items: [{ ...validDocument, [key]: {} }], next_cursor: null })] as const),
  ...[undefined, {}, 1, ''].map(cursor => ['cursor ' + String(cursor), () => parseDocuments({ items: [], next_cursor: cursor })] as const),
  ...['version_id', 'job_id', 'revision_label', 'sha256', 'status'].map(key => ['version ' + key, () => parseVersions({ items: [{ ...validVersion, [key]: {} }] })] as const),
  ...['job_id', 'version_id', 'stage', 'safe_error', 'retryable', 'status', 'progress'].map(key => ['job ' + key, () => parseJob({ ...validJob, [key]: {} })] as const),
  ...[NaN, Infinity, 0, -1, '600'].map(width_pt => ['width ' + String(width_pt), () => parsePage({ ...validPage, width_pt })] as const),
  ...[NaN, Infinity, 0, -1, '800'].map(height_pt => ['height ' + String(height_pt), () => parsePage({ ...validPage, height_pt })] as const),
  ...['region_id', 'kind', 'text', 'review_status', 'bbox'].map(key => ['region ' + key, () => parsePage({ ...validPage, regions: [{ ...validRegion, [key]: {} }] })] as const),
  ['invalid UUID', () => parseVersions({ items: [{ ...validVersion, version_id: 'not-uuid' }] })],
  ['nested library version', () => parseDocuments({ items: [{ ...validDocument, versions: [{ ...validVersion, version_id: undefined }] }], next_cursor: null })],
  ['unknown status', () => parseJob({ ...validJob, status: 'unknown' })],
  ['out-of-bounds progress', () => parseJob({ ...validJob, progress: 2 })],
  ['invalid page number', () => parsePage({ ...validPage, page_number: 1.5 })],
  ['invalid rotation', () => parsePage({ ...validPage, rotation: 45 })],
  ['invalid region bounds', () => parsePage({ ...validPage, regions: [{ ...validRegion, bbox: [0, 0, 2, 1] }] })],
] as const)('rejects invalid %s before rendering', (_name, parse) => {
  expect(parse).toThrow('Unexpected API response')
})

it('reports invalid successful JSON as an invalid response rather than a network outage', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>not JSON</html>')))
  await expect(request('/v1/documents', {}, parseDocuments)).rejects.toMatchObject({ status: 500, message: 'Unexpected API response. Check the backend and retry.' })
})
