import { render, screen, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi } from 'vitest'
import App from './App'

vi.mock('./Ingestion', () => ({ default: () => <div>Ingestion workspace</div> }))

const ready = { status: 'ready', checks: { database: 'ok', queue: 'ok' } }
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

describe('workspace readiness', () => {
  it.each([502, 504])('reports an unavailable upstream through the real Vite proxy (%s)', async status => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status })))
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Cannot reach the API' })).toBeVisible()
  })
  it('shows real readiness alongside the ingestion workspace', async () => {
    const fetcher = vi.fn().mockResolvedValue(reply(ready))
    vi.stubGlobal('fetch', fetcher)
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Dependencies ready' })).toBeVisible()
    expect(fetcher).toHaveBeenCalledWith('/api/health/ready', expect.objectContaining({ signal: expect.any(AbortSignal), cache: 'no-store' }))
    expect(screen.getByText('Ingestion workspace')).toBeVisible()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })
  it('distinguishes a reachable API with a failed dependency (503)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({ status: 'not_ready', checks: { database: 'ok', queue: 'error' } }, 503)))
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Dependencies need attention' })).toBeVisible()
    expect(screen.getByText('Queue unavailable')).toBeVisible()
    expect(screen.getByText('Database ready')).toBeVisible()
  })
  it('shows connection failure and retries to recovery', async () => {
    const fetcher = vi.fn().mockRejectedValueOnce(new TypeError('private detail')).mockResolvedValueOnce(reply(ready))
    vi.stubGlobal('fetch', fetcher)
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Cannot reach the API' })).toBeVisible()
    expect(screen.queryByText('private detail')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry connection' }))
    expect(await screen.findByRole('heading', { name: 'Dependencies ready' })).toBeVisible()
    expect(fetcher).toHaveBeenCalledTimes(2)
  })
  it('refreshes success without presenting stale status as current', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(reply(ready)).mockImplementationOnce(() => new Promise(() => {}))
    vi.stubGlobal('fetch', fetcher)
    render(<App />)
    await screen.findByRole('heading', { name: 'Dependencies ready' })
    await userEvent.click(screen.getByRole('button', { name: 'Refresh status' }))
    expect(screen.getByRole('heading', { name: 'Checking dependencies' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Checking…' })).toBeDisabled()
  })
  it.each([reply({ status: 'ready', checks: { database: 'error', queue: 'ok' } }), reply({ secret: 'private' }, 500)])('rejects unexpected responses without exposing details', async response => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Unexpected API response' })).toBeVisible()
    expect(screen.queryByText('private')).not.toBeInTheDocument()
  })
  it('bounds a hung request and allows retry', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn((_url, options) => new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError'))))))
    render(<App />)
    await act(() => vi.advanceTimersByTimeAsync(8000))
    expect(screen.getByRole('heading', { name: 'Cannot reach the API' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Retry connection' })).toBeEnabled()
  })
})
