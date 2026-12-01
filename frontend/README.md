# Posture Lab frontend (Area B)

React + TypeScript + Vite. The coach uses it in a browser on the same machine as the API (spec section 6.1).

Normal use: the API serves the built frontend from the same address, so the coach never runs a dev server. `docker compose up` builds it into the image; without Docker, run `npm ci && npm run build` here and start the API from the repository root (`uvicorn --factory backend.main:create_app`), then open http://localhost:8000. `POSTURE_LAB_FRONTEND_DIST` points elsewhere if needed.

Development only:

```
npm ci
npm run dev        # http://localhost:5173, forwards /api to http://localhost:8000 (override with POSTURE_LAB_API)
npm test           # screen tests (Vitest, fake API)
npm run typecheck
```

Updating dependencies: use npm 11 or later to change `package-lock.json` (`npx npm@11 install …`). npm 10.9 crashes while resolving vitest 5's optional peer dependencies ("Cannot read properties of null (reading 'edgesOut')"). `npm ci` from the committed lockfile works on npm 10, which is what CI uses.

Screens so far: home (retention flags, pending deletions, athlete list), athlete profile with consent and the printable notice, new session, settings, and the athlete's withdrawal page at `/withdraw`, which sits outside the coach layout.

All user-facing text here is scanned by `tests/test_copy_rules.py` against `docs/spec/NEVER_CLAIM.md`.
