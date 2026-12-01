# Posture Lab frontend (Area B)

React + TypeScript + Vite. The coach uses it in a browser on the same machine as the API (spec section 6.1).

```
npm ci
npm run dev        # http://localhost:5173, forwards /api to http://localhost:8000 (override with POSTURE_LAB_API)
npm test           # screen tests (Vitest, fake API)
npm run typecheck
```

Screens so far: home (retention flags, pending deletions, athlete list), athlete profile with consent and the printable notice, new session, settings, and the athlete's withdrawal page at `/withdraw`, which sits outside the coach layout.

All user-facing text here is scanned by `tests/test_copy_rules.py` against `docs/spec/NEVER_CLAIM.md`.
