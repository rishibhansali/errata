import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import Ingestion from './Ingestion'

const version = { version_id: '22222222-2222-4222-8222-222222222222', revision_label: 'Rev A', sha256: 'a'.repeat(64), status: 'succeeded', job_id: '44444444-4444-4444-8444-444444444444' }
const document = { document_id: '11111111-1111-4111-8111-111111111111', title: 'Synthetic source', manufacturer: 'Test', family_name: 'A', kind: 'datasheet', versions: [version] }
const page = { version_id: '22222222-2222-4222-8222-222222222222', page_number: 1, page_count: 2, width_pt: 600, height_pt: 800, rotation: 90, image_url: '/v1/images/page1', regions: [{ region_id: '55555555-5555-4555-8555-555555555555', kind: 'text', bbox: [.1, .2, .6, .4], text: 'Synthetic evidence', review_status: 'unreviewed' }] }
function mockApi(status = 'succeeded') {
  const fetcher = vi.fn(async (url: string) => new Response(JSON.stringify(url.includes('/jobs/') ? { job_id: '44444444-4444-4444-8444-444444444444', version_id: '22222222-2222-4222-8222-222222222222', status, stage: 'render', progress: .5, safe_error: null, retryable: false } : url.includes('/pages/') ? page : url.endsWith('/versions') ? { items: [version] } : { items: [document], next_cursor: null })))
  vi.stubGlobal('fetch', fetcher)
  return fetcher
}
it('sets text and URL input limits to the backend metadata bounds', () => {
  mockApi()
  render(<Ingestion />)
  for (const label of ['Manufacturer', 'Part family', 'Publisher document ID', 'Document title', 'Revision label', 'Human reviewer', 'Permitted local uses']) expect(screen.getByLabelText(label)).toHaveAttribute('maxlength', '500')
  for (const label of ['Source URL', 'Terms URL']) expect(screen.getByLabelText(label)).toHaveAttribute('maxlength', '2048')
})
it('shows immutable revision and keyboard-selectable regions only after the image loads', async () => {
  mockApi()
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  expect(await screen.findByText('Rev A')).toBeVisible()
  const img = await screen.findByRole('img', { name: /Page 1/ })
  expect(screen.queryByRole('button', { name: 'Highlight region 1' })).not.toBeInTheDocument()
  fireEvent.load(img)
  const region = screen.getByRole('button', { name: 'Highlight region 1' })
  expect(region).toHaveStyle({ left: '10%', top: '20%', width: '50%', height: '20%' })
  fireEvent.click(region)
  expect(screen.getByRole('button', { name: /1 · text/ })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText('SHA-256: ' + 'a'.repeat(64))).toBeVisible()
  expect(screen.getAllByText(/unreviewed/i).length).toBeGreaterThan(0)
})
it('polls active jobs, stops on unmount and never overlaps requests', async () => {
  vi.useFakeTimers()
  const fetcher = mockApi('running')
  const view = render(<Ingestion />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  fireEvent.click(screen.getByRole('button', { name: /Synthetic source/ }))
  await act(() => vi.advanceTimersByTimeAsync(0))
  const before = fetcher.mock.calls.filter(([url]) => url.includes('/jobs/')).length
  await act(() => vi.advanceTimersByTimeAsync(2000))
  expect(fetcher.mock.calls.filter(([url]) => url.includes('/jobs/')).length).toBe(before + 1)
  view.unmount()
  const count = fetcher.mock.calls.length
  await act(() => vi.advanceTimersByTimeAsync(30000))
  expect(fetcher).toHaveBeenCalledTimes(count)
})
it('offers manual recovery for unavailable document lists without showing private errors', async () => {
  let rejectRequest!: (reason: Error) => void
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((_resolve, reject) => { rejectRequest = reject })))
  render(<Ingestion />)
  expect(screen.getByRole('button', { name: 'Reload documents' })).toBeDisabled()
  await act(async () => { rejectRequest(new Error('private detail')) })
  await waitFor(() => expect(screen.getByRole('button', { name: 'Reload documents' })).toBeEnabled())
  expect(screen.queryByText('private detail')).not.toBeInTheDocument()
})
it('loads the complete revision list instead of treating the library summary as authoritative', async () => {
  const fetcher = mockApi()
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledWith('/api/v1/documents/11111111-1111-4111-8111-111111111111/versions', expect.anything()))
})
it('keeps the exact upload attempt across unavailable API retries and leaves approval blank initially', async () => {
  const posts: RequestInit[] = []
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options: RequestInit) => {
    if (options.method === 'POST') { posts.push(options); return posts.length === 1 ? new Response('', { status: 503 }) : new Response(JSON.stringify({ document_id: '11111111-1111-4111-8111-111111111111', version_id: '22222222-2222-4222-8222-222222222222', job_id: '44444444-4444-4444-8444-444444444444', status: 'queued' }), { status: 202 }) }
    return new Response(JSON.stringify({ items: [], next_cursor: null }))
  }))
  const user = userEvent.setup()
  render(<Ingestion />)
  await user.click(screen.getByText('Add a PDF'))
  expect(screen.getByRole('checkbox')).not.toBeChecked()
  expect(screen.getByLabelText('Human reviewer')).toHaveValue('')
  for (const [label, value] of Object.entries({ Manufacturer: 'Test', 'Part family': 'A', 'Publisher document ID': 'D1', 'Document title': 'Synthetic', 'Revision label': 'R1', 'Source URL': 'https://example.com', 'Terms URL': 'https://example.com/terms', 'Human reviewer': 'Test reviewer', 'Permitted local uses': 'Testing' })) await user.type(screen.getByLabelText(label), value)
  await user.upload(screen.getByLabelText('PDF file'), new File(['%PDF-test'], 'test.pdf', { type: 'application/pdf' }))
  await user.click(screen.getByRole('checkbox'))
  // jsdom does not reconcile file-input validity with user-event files; submit the form directly.
  fireEvent.submit(screen.getByRole('button', { name: 'Upload approved PDF' }).closest('form')!)
  fireEvent.submit((await screen.findByRole('button', { name: 'Retry same upload' })).closest('form')!)
  await screen.findByText(/Upload accepted/)
  expect(posts).toHaveLength(2)
  expect(posts[0].headers).toEqual(posts[1].headers)
  expect((posts[0].body as FormData).get('metadata')).toEqual((posts[1].body as FormData).get('metadata'))
})
it('pauses bounded polling and lets the user resume', async () => {
  vi.useFakeTimers()
  const fetcher = mockApi('running')
  render(<Ingestion />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  fireEvent.click(screen.getByRole('button', { name: /Synthetic source/ }))
  await act(() => vi.advanceTimersByTimeAsync(0))
  await act(() => vi.advanceTimersByTimeAsync(300_000))
  expect(screen.getByText(/Automatic checks paused/)).toBeVisible()
  expect(fetcher.mock.calls.filter(([url]) => url.includes('/jobs/'))).toHaveLength(150)
})
it.each([false, true])('offers processing retry only when the failed job allows it (%s)', async retryable => {
  const base = mockApi()
  const original = base.getMockImplementation()!
  base.mockImplementation(async (url: string) => url.includes('/jobs/') ? new Response(JSON.stringify({ job_id: '44444444-4444-4444-8444-444444444444', version_id: '22222222-2222-4222-8222-222222222222', status: 'failed', stage: 'render', progress: 0, safe_error: 'Rendering failed safely', retryable })) : original(url))
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await screen.findByText('Rendering failed safely')
  expect(Boolean(screen.queryByRole('button', { name: 'Retry processing' }))).toBe(retryable)
  if (retryable) {
    fireEvent.click(screen.getByRole('button', { name: 'Retry processing' }))
    await waitFor(() => expect(base).toHaveBeenCalledWith('/api/v1/jobs/44444444-4444-4444-8444-444444444444/retry', expect.objectContaining({ method: 'POST' })))
  }
})
it('stops polling on terminal state and on network errors, with manual recovery', async () => {
  vi.useFakeTimers()
  const base = mockApi()
  render(<Ingestion />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  fireEvent.click(screen.getByRole('button', { name: /Synthetic source/ }))
  await act(() => vi.advanceTimersByTimeAsync(20_000))
  expect(base.mock.calls.filter(([url]) => url.includes('/jobs/'))).toHaveLength(1)
  base.mockRejectedValueOnce(new TypeError('private network detail'))
  fireEvent.click(screen.getByRole('button', { name: 'Refresh job status' }))
  await act(() => vi.advanceTimersByTimeAsync(20_000))
  expect(base.mock.calls.filter(([url]) => url.includes('/jobs/'))).toHaveLength(2)
  expect(screen.getByText('Cannot reach the API. Check the connection and retry.')).toBeVisible()
})
it('switches immutable revision, clears old evidence and resets page navigation', async () => {
  const second = { ...version, version_id: '33333333-3333-4333-8333-333333333333', revision_label: 'Rev B', sha256: 'b'.repeat(64), job_id: '66666666-6666-4666-8666-666666666666' }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const isSecond = url.includes('/33333333-3333-4333-8333-333333333333/') || url.includes('/66666666-6666-4666-8666-666666666666')
    return new Response(JSON.stringify(url.endsWith('/versions') ? { items: [version, second] } : url.includes('/jobs/') ? { job_id: isSecond ? '66666666-6666-4666-8666-666666666666' : '44444444-4444-4444-8444-444444444444', version_id: isSecond ? '33333333-3333-4333-8333-333333333333' : '22222222-2222-4222-8222-222222222222', status: 'succeeded', stage: 'done', progress: 1, retryable: false, safe_error: null } : url.includes('/pages/') ? { ...page, version_id: isSecond ? '33333333-3333-4333-8333-333333333333' : '22222222-2222-4222-8222-222222222222', page_number: Number(url.split('/').at(-1)), regions: isSecond ? [] : page.regions } : { items: [document], next_cursor: null }))
  }))
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await screen.findByRole('img', { name: /Page 1/ })
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
  await screen.findByRole('img', { name: /Page 2/ })
  fireEvent.change(screen.getByLabelText('Document revision'), { target: { value: '33333333-3333-4333-8333-333333333333' } })
  expect(await screen.findByRole('img', { name: 'Page 1, revision Rev B' })).toBeVisible()
  expect(screen.queryByText('Synthetic evidence')).not.toBeInTheDocument()
  expect(screen.getByText('SHA-256: ' + 'b'.repeat(64))).toBeVisible()
})

it('retries a failed next cursor without discarding loaded documents', async () => {
  let attempts = 0
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (!url.includes('cursor=')) return new Response(JSON.stringify({ items: [document], next_cursor: 'cursor2' }))
    if (++attempts === 1) return new Response('', { status: 503 })
    return new Response(JSON.stringify({ items: [{ ...document, document_id: '11111111-1111-4111-8111-222222222222', title: 'Second source' }], next_cursor: null }))
  }))
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: 'Load more documents' }))
  await screen.findByRole('alert')
  fireEvent.click(screen.getByRole('button', { name: 'Load more documents' }))
  expect(await screen.findByRole('button', { name: /Second source/ })).toBeVisible()
  expect(screen.getByRole('button', { name: /Synthetic source/ })).toBeVisible()
  expect(attempts).toBe(2)
})

it.each([
  ['list', { ...document, title: { unexpected: true } }],
  ['version', { ...version, version_id: undefined }],
  ['job', { job_id: '44444444-4444-4444-8444-444444444444', version_id: '22222222-2222-4222-8222-222222222222', status: 'running', stage: {}, progress: .5, retryable: false, safe_error: null }],
  ['page', { ...page, regions: [{ ...page.regions[0], text: {} }] }],
])('recovers from malformed nested %s responses', async (kind, malformed) => {
  const fetcher = mockApi()
  const original = fetcher.getMockImplementation()!
  let invalid = true
  fetcher.mockImplementation(async (url: string) => {
    const match = kind === 'list' ? url.includes('?limit') : kind === 'version' ? url.endsWith('/versions') : kind === 'job' ? url.includes('/jobs/') : url.includes('/pages/')
    if (invalid && match) return new Response(JSON.stringify(kind === 'list' ? { items: [malformed], next_cursor: null } : kind === 'version' ? { items: [malformed] } : malformed))
    return original(url)
  })
  render(<Ingestion />)
  if (kind !== 'list') fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Unexpected API response')
  invalid = false
  fireEvent.click(screen.getByRole('button', { name: kind === 'job' ? 'Refresh job status' : kind === 'page' ? 'Refresh page' : 'Reload documents' }))
  await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  expect(screen.getByRole('heading', { name: 'Source library' })).toBeVisible()
})

it('aborts old revision requests and ignores responses that arrive after the switch', async () => {
  const oldId = version.version_id
  const next = { ...version, version_id: '33333333-3333-4333-8333-333333333333', revision_label: 'Rev B', job_id: '66666666-6666-4666-8666-666666666666' }
  const pending: { signal: AbortSignal; resolve: (response: Response) => void; job: boolean }[] = []
  vi.stubGlobal('fetch', vi.fn((url: string, options: RequestInit) => {
    if (url.includes(`/versions/${oldId}/pages/`) || url.endsWith(`/jobs/${version.job_id}`)) return new Promise<Response>(resolve => pending.push({ signal: options.signal!, resolve, job: url.includes('/jobs/') }))
    return Promise.resolve(new Response(JSON.stringify(url.endsWith('/versions') ? { items: [version, next] } : url.includes('/jobs/') ? { job_id: next.job_id, version_id: next.version_id, status: 'succeeded', stage: 'complete', progress: 1, safe_error: null, retryable: false } : url.includes('/pages/') ? { ...page, version_id: next.version_id, regions: [] } : { items: [document], next_cursor: null })))
  }))
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await waitFor(() => expect(pending).toHaveLength(2))
  fireEvent.change(screen.getByLabelText('Document revision'), { target: { value: next.version_id } })
  await screen.findByRole('img', { name: 'Page 1, revision Rev B' })
  expect(pending.every(item => item.signal.aborted)).toBe(true)
  await act(async () => pending.forEach(item => item.resolve(new Response(JSON.stringify(item.job ? { job_id: version.job_id, version_id: oldId, status: 'failed', stage: 'obsolete job', progress: 0, safe_error: 'Old revision failure', retryable: true } : page)))))
  expect(screen.queryByText('Synthetic evidence')).not.toBeInTheDocument()
  expect(screen.queryByText('Old revision failure')).not.toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Page 1, revision Rev B' })).toBeVisible()
})

it('hides overlays on image failure and restores them only after a refreshed image loads', async () => {
  mockApi()
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  const img = await screen.findByRole('img', { name: /Page 1/ })
  fireEvent.load(img)
  fireEvent.error(img)
  expect(screen.getByRole('alert')).toHaveTextContent('Page image unavailable')
  expect(screen.queryByRole('button', { name: 'Highlight region 1' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Refresh page' }))
  const refreshed = await screen.findByRole('img', { name: /Page 1/ })
  expect(refreshed).not.toBe(img)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Highlight region 1' })).not.toBeInTheDocument()
  fireEvent.load(refreshed)
  expect(screen.getByRole('button', { name: 'Highlight region 1' })).toBeVisible()
})
