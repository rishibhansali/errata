// Isolated browser contract fixture. Never used by the application or a real API.
import { createServer as httpServer } from 'node:http'
import { createServer } from 'vite'

const docId = '11111111-1111-4111-8111-111111111111'
const versionId = '22222222-2222-4222-8222-222222222222'
const secondId = '33333333-3333-4333-8333-333333333333'
const jobId = '44444444-4444-4444-8444-444444444444'
const secondJob = '66666666-6666-4666-8666-666666666666'
const versions = [versionId, secondId].map((version_id, index) => ({ version_id, revision_label: index ? 'Revision B · synthetic' : 'Revision A · synthetic', sha256: (index ? 'b' : 'a').repeat(64), status: 'succeeded', job_id: index ? secondJob : jobId }))
const server = httpServer((req, res) => {
  const path = new URL(req.url, 'http://127.0.0.1').pathname
  let body
  if (path === '/health/ready') body = { status: 'ready', checks: { database: 'ok', queue: 'ok' } }
  else if (path === '/v1/documents' && req.method === 'POST') { req.resume(); res.statusCode = 202; body = { document_id: docId, version_id: versionId, job_id: jobId, status: 'queued' } }
  else if (path === '/v1/documents') body = { items: [{ document_id: docId, title: 'SYNTHETIC · Signal reference', manufacturer: 'Example publisher', family_name: 'Test family', kind: 'datasheet', versions }], next_cursor: null }
  else if (path.endsWith('/versions')) body = { items: versions }
  else if (path.includes('/jobs/')) body = { job_id: path.split('/').at(-1), version_id: path.endsWith(secondJob) ? secondId : versionId, status: 'succeeded', stage: 'complete', progress: 1, safe_error: null, retryable: false }
  else if (path.includes('/pages/')) {
    const id = path.split('/')[3]
    body = { version_id: id, page_number: Number(path.split('/').at(-1)), page_count: 2, width_pt: 600, height_pt: 400, rotation: 90, image_url: '/v1/fixture-image', regions: [{ region_id: '55555555-5555-4555-8555-555555555555', kind: 'text', bbox: [.1, .3, .9, .5], text: 'SYNTHETIC TEST ONLY — Supply range: 2.7–3.6 V. Not reviewed evidence.', review_status: 'unreviewed' }] }
  } else if (path === '/v1/fixture-image') {
    res.setHeader('Content-Type', 'image/svg+xml')
    res.end('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400" viewBox="0 0 600 400"><rect width="600" height="400" fill="white"/><text x="60" y="65" font-family="sans-serif" font-size="23" fill="#294f3f">SYNTHETIC TEST PAGE</text><rect x="60" y="120" width="480" height="80" fill="#f1f3ed"/><text x="75" y="155" font-family="sans-serif" font-size="19">Supply range: 2.7–3.6 V</text><text x="75" y="181" font-family="sans-serif" font-size="14">Test fixture · not reviewed evidence</text><text x="60" y="300" font-family="sans-serif" font-size="13">Coordinates are already corrected for page rotation.</text></svg>')
    return
  } else { res.statusCode = 404; body = { error: { code: 'not_found' } } }
  res.setHeader('Content-Type', 'application/json'); res.end(JSON.stringify(body))
})
server.listen(8178, '127.0.0.1')
const vite = await createServer({ server: { port: 5178, strictPort: true, proxy: { '/api': { target: 'http://127.0.0.1:8178', rewrite: path => path.replace(/^\/api/, '') } } }, plugins: [{ name: 'fixture-label', transformIndexHtml: html => html.replace('<body>', '<body><div style="padding:12px;background:#653d16;color:white;text-align:center">CONTRACT FIXTURE ONLY · simulated services and synthetic page · not backend integration</div>') }] })
await vite.listen()
console.log('Visual fixture only: http://127.0.0.1:5178 (fixture API 8178)')
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, async () => { await vite.close(); server.close(); process.exit(0) })
