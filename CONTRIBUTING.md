# Contributing to CodeDoctor AI

Thanks for helping improve CodeDoctor AI. This project values working software over impressive demos.

## Ground rules

1. **No simulated features.** Do not add buttons, API results, detections, screenshots or download links that are not backed by real work.
2. **Verify fixes.** A proposed code change must be re-analyzed before it can be reported as verified.
3. **Validate conversions.** New deterministic converters need a parser check or a documented, tested validator.
4. **Never silently delete code.** Fixes must be diffs, and applying them must create a restore point.
5. **Never execute user code on the backend host.** Analysis is static; only the build runner may spawn toolchains, and it must stay resource-limited.

## Development setup

```bash
cp .env.example .env

# backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend
cd frontend
npm ci
npm run dev
```

Build the frontend with `npm run build`; FastAPI serves `frontend/dist` when it exists.

## Adding an analyzer rule

- Put the rule in `backend/app/analyzers/engine.py`.
- Give it a stable rule id, a severity, a line/column, an explanation and an actionable suggestion.
- If a safe automatic fix exists, add it to `apply_deterministic_fix` and make sure `verify_fix` returns `verified: true` for the fixed output.
- Add a test in `backend/tests/test_analysis.py` that fails without the rule and passes with it.

## Adding a converter

- Add the pair to `DETERMINISTIC_PAIRS` only if the output can be validated.
- Use real parsers; never build output by fragile string replacement where a parser exists.
- Report every limitation in the result; set `verified` from the validator.
- Cover round-trips and invalid input in `backend/tests/test_converters.py`.

## Frontend conventions

- React 18 + TypeScript, strict mode. No `any` unless unavoidable and explained.
- Use the shared API client in `src/api.ts`; never hardcode backend URLs.
- Reuse the design tokens in `src/index.css` and Tailwind config (`panel`, `btn-primary`, `input`, …).
- Monaco is bundled locally; do not switch to a CDN loader.
- Every async action needs a busy state, an error path and a toast.

## Pull requests

- Keep changes focused and describe the real behavior change.
- Include tests for behavior changes.
- Run `cd backend && pytest -q` and `cd frontend && npm run build` before pushing.
- Mention any new environment variables or toolchain requirements.

## Commit style

Short imperative subject lines, for example:

```
add SQL injection rule for string concatenation
fix Gradle namespace for generated WebView projects
```

By contributing you agree that your work is licensed under the MIT license.
