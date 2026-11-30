# Frontend foundation

## Runtime workflow

Use a project-local official Node archive, never a global install. From the project
root, create `frontend/.runtime`, download Node 24.22.3 and its SHASUMS256.txt from
https://nodejs.org/dist/v24.22.3/, verify SHA-256, then extract into that directory.
This macOS arm64 machine uses `node-v24.22.3-darwin-arm64.tar.gz`.
Set PATH for each command to `$PWD/frontend/.runtime/node-v24.22.3-darwin-arm64/bin:$PATH`.
The bundled npm is 11.19.1. Dependencies and npm cache stay under frontend.
No existing global runtime is needed or modified.

Node 24 is an LTS release per https://nodejs.org/en/about/previous-releases;
Vite supports Node 20.19+ or 22.12+ per https://vite.dev/guide/.
Exact package compatibility will also be checked against npm publisher metadata.

## Execution ledger

Task 2: implemented and locally verified. Shared contract is `/api/health/ready`, proxy strips `/api` and
forwards to `http://127.0.0.1:8000`; UI binds 127.0.0.1:5173.
Ruling: keep this bounded task ledger here rather than outside owned paths.
Ruling: review locally without helpers because dispatch explicitly forbids helpers;
coordinator performs independent integration review.

## Dependency selection

Publisher metadata was read directly from `https://registry.npmjs.org/<package>/latest`
before installation. All direct versions are exact in `frontend/package.json`;
`package-lock.json` records transitive versions, integrity and license metadata.

| Packages | Selected version | License / upstream source |
|---|---|---|
| React, React DOM | 19.3.1 | [MIT](https://github.com/facebook/react/blob/main/LICENSE) |
| TypeScript | 7.0.2 | [Apache-2.0](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) |
| Vite | 8.4.0 | [MIT](https://github.com/vitejs/vite/blob/main/LICENSE) |
| Vite React plugin | 6.3.0 | [MIT](https://github.com/vitejs/vite-plugin-react/blob/main/LICENSE) |
| Vitest | 5.1.2 | [MIT](https://github.com/vitest-dev/vitest/blob/main/LICENSE) |
| jsdom | 31.0.1 | [MIT](https://github.com/jsdom/jsdom/blob/main/LICENSE.txt) |
| Testing Library React / user-event / jest-dom | 16.3.3 / 14.6.13 / 8.0.0 | MIT; [React](https://github.com/testing-library/react-testing-library/blob/main/LICENSE), [user-event](https://github.com/testing-library/user-event/blob/main/LICENSE), [jest-dom](https://github.com/testing-library/jest-dom/blob/main/LICENSE) |
| React / React DOM / Node type definitions | 19.3.3 / 19.3.0 / 26.6.11 | [MIT](https://github.com/DefinitelyTyped/DefinitelyTyped/blob/master/LICENSE) |
| Node / bundled npm | 24.22.3 / 11.19.1 | [Node license and bundled notices](https://github.com/nodejs/node/blob/v24.22.3/LICENSE), [npm Artistic-2.0](https://github.com/npm/cli/blob/latest/LICENSE) |

Vite/plugin require Node `^20.19.0 || >=22.12.0`; Vitest requires
`^22.12.0 || ^24.0.0 || >=26.0.0`; jsdom requires
`^22.22.2 || ^24.15.0 || >=26.0.0`. Selected Node satisfies all three.
React DOM requires matching React `^19.3.1`; Testing Library supports React 19.
The React plugin supports Vite 8; Vitest supports Vite 6.4/7/8.
Type definitions do not enable newer Node APIs; the implementation uses only the
selected runtime's APIs. These sources describe licenses, not a legal audit.

## Reproduce locally

From the repository root on macOS Apple Silicon:

```sh
python3 -m venv .venv
.venv/bin/python scripts/check_docs.py
mkdir -p frontend/.runtime
curl -fsSL https://nodejs.org/dist/v24.22.3/node-v24.22.3-darwin-arm64.tar.gz -o frontend/.runtime/node-v24.22.3-darwin-arm64.tar.gz
curl -fsSL https://nodejs.org/dist/v24.22.3/SHASUMS256.txt -o frontend/.runtime/SHASUMS256.txt
.venv/bin/python -c 'import hashlib,pathlib; p=pathlib.Path("frontend/.runtime/node-v24.22.3-darwin-arm64.tar.gz"); expected=next(l.split()[0] for l in pathlib.Path("frontend/.runtime/SHASUMS256.txt").read_text().splitlines() if l.endswith(p.name)); assert hashlib.sha256(p.read_bytes()).hexdigest()==expected; print("SHA256 verified")'
tar -xzf frontend/.runtime/node-v24.22.3-darwin-arm64.tar.gz -C frontend/.runtime
export PATH="$PWD/frontend/.runtime/node-v24.22.3-darwin-arm64/bin:$PATH"
cd frontend
node --version
npm --version
npm ci
npm test
npm run build
npm run dev
```

Other platforms must use the matching official archive and adjust PATH; only the
macOS arm64 workflow above was verified here. Run npm commands **inside frontend**
so the relative npm cache stays there. No global packages or runtime settings change.
Runtime, cache, node_modules and build outputs are ignored by `frontend/.gitignore`.
No root ignore changes are required.

Open http://127.0.0.1:5173. No frontend env variables, keys, cloud services or model
downloads are required. Full readiness additionally requires the backend on
127.0.0.1:8000 and its configured database and queue; use the backend foundation
setup instructions after coordinator integration. Frontend tests/build work without
those services. No upload or question API exists in this slice.

`npm run preview` serves the production build on the same port (stop dev first).
Both dev and preview proxy `/api` to loopback port 8000 and strip `/api`.
Static production hosting must supply the same reverse proxy; Vite preview is a
local verification server, not a deployment architecture.

## Design and learning exercise

`src/App.tsx` checks readiness on mount and on explicit refresh/retry. A new check
clears previous status, disables duplicate requests, times out after eight seconds
and aborts on unmount. Only contract-valid 200/503 payloads produce dependency
badges. Network/timeout failures, unexpected responses and degraded readiness have
different messages; raw backend responses and exception details are never rendered.
Pending ingestion and evidence panels intentionally have no simulated controls.

Run `curl -i http://127.0.0.1:5173/api/health/ready`, stop the queue, refresh, then
restore it and refresh again. Compare with `curl -i http://127.0.0.1:8000/health/live`:
explain why a live API can still have unavailable dependencies. Read the status
validation in `App.tsx` and change a test payload's status/checks to see why a
contradictory response must not claim readiness.

## Verification record and integration notes

- Runtime archive SHA-256 matched official SHASUMS256.txt; local `node --version`
  returned `v24.22.3`, `npm --version` returned `11.19.1`.
- Initial seven behavior tests failed against the empty shell; implementation
  passed all seven. Real Vite smoke returned 502 with the backend absent, so two
  regression tests for proxy 502/504 were added, observed failing, then fixed.
- Clean `npm ci` passed (99 packages, 0 audit vulnerabilities at this run).
  npm warned that optional `fsevents@2.3.3` install scripts were not approved;
  no global or script approval was made, and tests/build/dev worked as installed.
- `npm test`: **9 passed**. Coverage includes 200, 503, rejected fetch, retry,
  refreshing stale readiness, invalid contracts, timeout, proxy 502/504.
- `npm run build`: **passed**, TypeScript check plus Vite production bundle.
  Initial build failed on a missing CSS module declaration; `vite-env.d.ts`
  supplies Vite's official client types and the build passed afterward.
- `.venv/bin/python scripts/check_docs.py`: **passed**, 13 Markdown files.
- Real Vite dev smoke: `/api/health/ready` first returned **502** without API;
  after the locally running backend became available it returned **503** with
  `database:error, queue:error`. Direct `/health/live` returned **200**. No mock
  server or fabricated readiness response was used for these smoke requests.
- Production `npm run preview` smoke also returned the real **503** through
  `/api/health/ready`; Orca reload rendered the production bundle and degraded state.
- Orca desktop screenshot inspected at 1419px wide; mobile full-page screenshot
  inspected at 390px wide. The layout wraps without horizontal clipping; mobile
  retry was clicked and displayed the real degraded dependency response.
- Python urllib upstream metadata lookup failed due to the local interpreter's
  CA configuration; retried with system curl and normal TLS verification, without
  changing certificates or disabling verification.

Ruling: real all-services-ready smoke remains the coordinator's integration gate;
this worker does not own service installation or configuration. Success is tested
at the HTTP boundary, while live checks here demonstrate unavailable/degraded
services. No G1 completion, ingestion or answer capability is claimed.

Requested coordinator updates (not edited by this worker): add the frontend local
Node/archive workflow to root AGENTS.md and link this guide; add CI Node 24.22.3,
working-directory frontend, `npm ci`, `npm test`, `npm run build`; retain root docs
checks and run the complete backend/frontend checks from main after integration.
No root ignore changes. Review performed locally without helper workers under
the explicit dispatch constraint; independent integration review remains required.
