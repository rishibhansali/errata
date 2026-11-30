import { describe, expect, it, vi } from 'vitest'
import { metadataFrom, upload, request, regionStyle, imagePath } from './ingestion-api'

export const fields = { manufacturer: 'Example', family_name: 'A', publisher_document_id: 'D1', title: 'Synthetic document', kind: 'datasheet', revision_label: 'R1', source_url: 'https://example.com/source', terms_url: 'https://example.com/terms', review_by: 'Test reviewer', permitted_uses: 'Local testing' }
describe('ingestion contract', () => {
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
    const fetcher = vi.fn().mockImplementation(async () => new Response(JSON.stringify({ document_id: 'd', version_id: 'v', job_id: 'j', status: 'queued' }), { status }))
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
