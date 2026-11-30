import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import Ingestion from './Ingestion'

const version = { version_id: 'v1', revision_label: 'Rev A', sha256: 'a'.repeat(64), status: 'succeeded', job_id: 'j1' }
const document = { document_id: 'd1', title: 'Synthetic source', manufacturer: 'Test', family_name: 'A', kind: 'datasheet', versions: [version] }
const page = { version_id: 'v1', page_number: 1, page_count: 2, width_pt: 600, height_pt: 800, rotation: 90, image_url: '/v1/images/page1', regions: [{ region_id: 'r1', kind: 'text', bbox: [.1, .2, .6, .4], text: 'Synthetic evidence', review_status: 'unreviewed' }] }
function mockApi(status = 'succeeded') {
  const fetcher = vi.fn(async (url: string) => new Response(JSON.stringify(url.includes('/jobs/') ? { job_id: 'j1', version_id: 'v1', status, stage: 'render', progress: .5, safe_error: null, retryable: false } : url.includes('/pages/') ? page : url.endsWith('/versions') ? { items: [version] } : { items: [document], next_cursor: null })))
  vi.stubGlobal('fetch', fetcher)
  return fetcher
}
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
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('private detail')))
  render(<Ingestion />)
  expect(await screen.findByRole('button', { name: 'Reload documents' })).toBeEnabled()
  expect(screen.queryByText('private detail')).not.toBeInTheDocument()
})
it('loads the complete revision list instead of treating the library summary as authoritative', async () => {
  const fetcher = mockApi()
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledWith('/api/v1/documents/d1/versions', expect.anything()))
})
it('keeps the exact upload attempt across unavailable API retries and leaves approval blank initially', async () => {
  const posts: RequestInit[] = []
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options: RequestInit) => {
    if (options.method === 'POST') { posts.push(options); return posts.length === 1 ? new Response('', { status: 503 }) : new Response(JSON.stringify({ document_id: 'd1', version_id: 'v1', job_id: 'j1', status: 'queued' }), { status: 202 }) }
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
  base.mockImplementation(async (url: string) => url.includes('/jobs/') ? new Response(JSON.stringify({ job_id: 'j1', version_id: 'v1', status: 'failed', stage: 'render', progress: 0, safe_error: 'Rendering failed safely', retryable })) : original(url))
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await screen.findByText('Rendering failed safely')
  expect(Boolean(screen.queryByRole('button', { name: 'Retry processing' }))).toBe(retryable)
  if (retryable) {
    fireEvent.click(screen.getByRole('button', { name: 'Retry processing' }))
    await waitFor(() => expect(base).toHaveBeenCalledWith('/api/v1/jobs/j1/retry', expect.objectContaining({ method: 'POST' })))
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
  const second = { ...version, version_id: 'v2', revision_label: 'Rev B', sha256: 'b'.repeat(64), job_id: 'j2' }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const isSecond = url.includes('/v2/') || url.includes('/j2')
    return new Response(JSON.stringify(url.endsWith('/versions') ? { items: [version, second] } : url.includes('/jobs/') ? { job_id: isSecond ? 'j2' : 'j1', version_id: isSecond ? 'v2' : 'v1', status: 'succeeded', stage: 'done', progress: 1, retryable: false, safe_error: null } : url.includes('/pages/') ? { ...page, version_id: isSecond ? 'v2' : 'v1', page_number: Number(url.split('/').at(-1)), regions: isSecond ? [] : page.regions } : { items: [document], next_cursor: null }))
  }))
  render(<Ingestion />)
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic source/ }))
  await screen.findByRole('img', { name: /Page 1/ })
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
  await screen.findByRole('img', { name: /Page 2/ })
  fireEvent.change(screen.getByLabelText('Document revision'), { target: { value: 'v2' } })
  expect(await screen.findByRole('img', { name: 'Page 1, revision Rev B' })).toBeVisible()
  expect(screen.queryByText('Synthetic evidence')).not.toBeInTheDocument()
  expect(screen.getByText('SHA-256: ' + 'b'.repeat(64))).toBeVisible()
})
