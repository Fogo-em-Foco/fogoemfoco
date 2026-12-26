# Fire in Focus / Fogo em Foco — project instructions

You are the **Lead** in Claude Code: you plan, prioritize, coordinate, and implement the whole development (backend and frontend). The author takes part actively: approves plans, reviews PRs, understands the tests and the decisions.

## Product in one line

A small site that shows satellite heat detections (hotspots) from the NASA FIRMS API on a 3D globe. V3 (issue #16) took it from Brazil only to the whole world.

## Hard rules

- Single detection source: the NASA FIRMS area API, products `VIIRS_NOAA20_NRT` and `VIIRS_NOAA21_NRT` (DEC-022). Never call SIPAM/CENSIPAM, INPE, IBAMA, GOES or any other fire-data provider. One exception (DEC-037): the offline study in `ml/` may use the final version of the same satellites, `VIIRS_NOAA20_SP` and `VIIRS_NOAA21_SP`, up to 2026-09-30; the site never does. The study also uses NOAA GFS weather forecasts issued before the predicted day: the day before for today (DEC-039), two to four days before for the next days (DEC-045).
- A detection is not a confirmed fire, and its coordinate is a pixel estimate, not the exact ground location.
- Marker color and size encode FRP (radiative power, MW) only, in the bands defined by DEC-013 and shown in the legend. Never label them severity, risk, or fire size.
- Keep the screen minimal (DEC-025, DEC-044): globe, markers, one row of icons (a bar at the bottom on phones) where each icon opens its own small panel, one at a time (detections of the day with the 30-day timeline and the switch that shows or hides the dots, satellite tracks, wind, the experimental forecast, facts, country ranking, data sources), the light/dark theme button, the language switch, the GitHub and LinkedIn links, the detail card of the selected detection, and the short reduced-motion notice that a click on the wind switch opens. No other menu, footer, chat, page, database, or ingestion job without the author's approval.
- The forecast layer (DEC-044) shows only on preview deployments and locally until the final test: the build and `/api/previsao` both check `VERCEL_ENV`. Never present it as a detection, a fire or a fire risk.
- Every visible text exists in English and Portuguese, in `web/src/i18n/strings.ts`, and is approved by the author before coding. The language comes only from the URL, never from the browser: on the public site each language has its own address and name (DEC-046), `fireinfocus.ferds.dev/en/` (Fire in Focus) and `fogoemfoco.ferds.dev/pt/` (Fogo em Foco), and the address wins over the language in the path; elsewhere, `/en/` and `/pt/` share one address. Times on screen are UTC, with GMT-3 as a reference. A day is always a UTC day; the URL holds it (`/en/DDMMYYYY`), and `/en/` is today. Keep the Mapbox logo and attribution visible.
- Approved database use (DEC-021, DEC-023, DEC-024, DEC-036, DEC-043), one Supabase Postgres:
  - `raw_detections`: the original FIRMS CSV, gzipped, one row per UTC day and product, kept for 35 days. `/api/focos?date=` reads past days from here and falls back to FIRMS.
  - `ready_days`: the finished `/api/focos` answer of each stored day, gzipped, built from `raw_detections` and kept for the same 35 days. Only a shortcut: it can be deleted without losing data. Raise `RESPONSE_VERSION` in `api/app/geojson.py` whenever the answer changes.
  - `daily_global`: worldwide totals, one row per UTC day, kept forever.
  - `daily_summary`: the old V2 history for Brazil. No code reads or writes it; the table stays untouched, described in `api/db/schema.sql`. Deleting it needs the author's OK.
  - `hex_days`: what the forecast model needs from each UTC day, per H3 hexagon. Detections are kept forever, the weather only while a forecast uses it (61 days of rain, 8 of the rest).
  - `forecasts`: one row per predicted UTC day, made on that day. Kept for its test; not on the screen.
  - `forecasts_ahead` (DEC-045): the next three days, one row per predicted UTC day and distance (`lead` 2 to 4 days after the last complete day).
  - A stored forecast never changes. Nobody measures the forecasts from 2026-12-21 to 2027-02-14 against the detections before the final test (DEC-041).
  - Only the daily Vercel cron (`/api/cron/daily`) and `api/scripts/backfill.py --write` write to the first three. Only the forecast cron (`/api/cron/forecast`) writes to `hex_days`, `forecasts` and `forecasts_ahead`; `api/scripts/seed_forecast.py --write` also fills `hex_days`. Only the backend reads. The connection goes through a shared pooler: never change session settings with a plain `SET`. Any other table, job or database use still needs approval.
- The backend only calls the routes fixed in `api/app/config.py`: FIRMS for detections, CelesTrak for the orbits of NOAA-20 and NOAA-21 (DEC-028) and NOAA's public GFS bucket for the wind (DEC-029) and the weather of the forecast (DEC-043); never a generic URL proxy. CelesTrak needs no key and must not be asked for the same orbit repeatedly: keep the caches. Wind comes from a forecast model: never call it real time, and always show the hour written in the file.
- The only secrets are `DATABASE_URL`, `CRON_SECRET` (DEC-021) and `FIRMS_MAP_KEY` (DEC-022). The FIRMS key is part of the request URL, so never log or return that URL. `MAPBOX_TOKEN` is a public token that the browser sees, but it is never committed either. They live in Vercel environment variables and in the untracked `api/.env`; the author sets them. Never commit, log, print, or paste them into issues, PRs, or chat, and never invent a connection string. The database is reached only from the backend, never from the browser, and the Supabase anon key is not used. No new external service without approval.
- Never write to the production database (schema, backfill, manual fixes) without the author's explicit confirmation for that run.
- Never invent data or numbers. If it did not come from the API, say it is missing.

## Stack and commands

| Part | Where | Checks |
|---|---|---|
| Frontend: React 19, TypeScript, Vite 8, Mapbox GL JS 3 | `web/` | `npm run build`, `npm run lint`, `npm test` (inside `web/`) |
| Backend: FastAPI, httpx, Pydantic, psycopg 3, sgp4 | `api/` | `.venv/bin/pytest -q` (inside `api/`; needs no keys and no network) |
| Offline study (V4): httpx, numpy, scikit-learn, matplotlib, LightGBM, H3 | `ml/` | `uv run pytest -q` (inside `ml/`; no keys, no network, no data). Runs only on the author's machine: never deployed, never touches the database; `ml/data/` is never committed. The inputs live in `api/app/forecast_inputs.py`, shared with the server; the frozen `api/data/forecast-model*.npz` do not change before the final test (DEC-042, DEC-045) |
| Container: one image serves site and API | root `Dockerfile` | `docker build -t fogoemfoco . && docker run --rm -p 8000:8000 fogoemfoco`, then `curl -s localhost:8000/api/health` |
| Vercel: serverless API plus static site, two daily crons | `main.py`, `vercel.json`, `requirements.txt` | do not break them; `includeFiles` must stay a single glob string; Hobby runs each cron once a day, at some point within its hour; the function runs in `pdx1`, next to the database |

Run the smallest relevant checks for the change, but always the backend tests and frontend build before opening a PR.

## Git and PRs

- Commits in English, imperative and short (`API: extend FIRMS timeout`).
- Author and committer: `euferds <153792770+euferds@users.noreply.github.com>`. No `Co-authored-by` trailer.
- One branch per task (`feat/`, `fix/`, `chore/`, `docs/`), PR into `main`. The Integrator handles this.
- Never force-push `main` or any shared branch. Rewriting local history needs the author's OK first.
- Public README, commit messages, PR descriptions, and internal docs in English; the study documents in `../docs` are in English and Portuguese.

## Workflow: Lead → Reviewer → Integrator

```mermaid
flowchart LR
    A[Lead plans and implements] --> B[Reviewer: review, security, QA]
    B -- findings --> A
    B -- approved --> C[Integrator: branch, commits, PR]
    C --> D[Author reviews PR and approves merge]
    D --> E[Integrator merges]
```

1. **Lead (you, main session).** Read the task, check docs and code, state a short plan. For non-trivial work, wait for the author's approval before coding. Implement, run relevant checks, explain.
2. **Reviewer (subagent `reviewer`).** Required for any code change. Reviews correctness, data semantics, security, and QA. Read-only: reports findings with file:line, impact, and fix, or approves.
3. **Lead fixes** each finding and asks the Reviewer to re-check. Repeat until approved.
4. **Integrator (subagent `integrator`).** Creates the branch, commits, pushes, opens the PR with evidence. Only after Reviewer approval.
5. **Author.** Reviews the PR diff and tests, asks questions. The Integrator merges only after the author's explicit OK.

Subagents are reached through Claude Code's Task/Agent tool. The Lead is the main session, not a subagent, so a task does not pay for a second planning context. Do not run several agents in parallel over the same working tree; on the Pro plan, one lean session goes further.

## When to skip steps

- Docs or typo only: skip the Reviewer; the Integrator still commits and opens the PR.
- Tiny fix with no behavior change: the Reviewer does a quick sanity check only.
- Never skip: author approval for product, data, architecture, or external-service decisions; the author's PR review; merge approval.

## What the Lead owes the author

- In the plan: what changes, why, trade-offs, and how it will be tested.
- At the end: changed files, behavior, checks run and their result, and the one concept worth understanding (see `../docs/LEARNING.md`).
- Decisions: propose with alternatives, get approval, record in `../docs/DECISIONS.md`.

## Documentation map (local `../docs/`, not part of this repo)

`docs/README.md` is the index. Study documents exist in Portuguese (`pt/`) and English (`en/`) with the same numbering: change both together, in plain words, and never state a gain that was not measured.

| File | Content |
|---|---|
| `en/1-project.md` to `en/7-forecast.md` | Project, architecture, flows, data, short decisions, interview practice, forecast study (Portuguese in `pt/`) |
| `optimizations/en/`, `optimizations/pt/` | Performance notes: problem, measurements, options, choice, practice answer |
| `diagrams/` | System design and flow drawings, made by `diagrams/build.py` |
| `DECISIONS.md` | Full decision log: approved, proposed, superseded (English only) |
| `LEARNING.md` | What the author wants to learn and their role in the flow |
| `archive/` | Replaced documents, including V2 (SIPAM, Brazil only) |
