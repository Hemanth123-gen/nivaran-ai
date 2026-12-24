# Nivaran AI — project log and handoff

**Read this file first.** It is the single source of truth for this project. Anyone continuing the work (you on
another laptop, a teammate, Antigravity, Claude Code or any other AI assistant) should read it top to bottom, then
continue from **"Next step"**. After every working session, add an entry to the **Session log** at the bottom and
update **Current status** and **Next step**.

- Team: Hemanth and Muniraja
- Started: 23 Dec 2026
- Folder: `C:\Users\gener\Documents\projects\nivaran-ai` (local only, no GitHub; copy the whole folder to move it to another machine)

---

## 1. What we are building

**Nivaran AI** is our entry for the **HackFusion 4.0** problem statement (https://hackfusion.in/problem-statement):
an agentic, multi-agent grievance redressal system for a Maharashtra district (Nanded geography, 16 talukas,
20 departments).

- Citizens file complaints by **voice or text in Marathi, Hindi or English**.
- Three AI agents understand, check and act on each complaint; a **policy gate in code** decides what the AI may do.
- Every sensitive, identity-hiding or low-confidence case goes to a **human**. AI never rejects a grievance, never
  decides liability and never closes a sensitive case.
- Duplicate complaints are grouped into incidents; **SLA breaches are predicted** and escalated early.
- Every AI step is traced (Langfuse) and written to an audit log under the actor `AI_SYSTEM`.
- Judges focus on **scalability, security and low latency** (government data).

### Source documents

| Document | Where |
|---|---|
| PRD (full requirements, 13 pages) | `C:\Users\gener\Documents\Nivaran AI - Grievance Redressal MVP PRD (short).pdf` and the Claude Doc https://claude.ai/artifact/Ph2W5iwS3KnpJtV4yPMgNM |
| UI design (Figma, follows the team Design SOP) | https://www.figma.com/design/5D1dEfcicve8KlfyC9Z1uz (file "Nivaran AI — UI design", in the student team) |
| Design SOP (rules for all design work) | WhatsApp transfer `DESIGN SOP.pdf` (summary in section 6) |
| UX reference: Mitra demo video (13 min) | WhatsApp transfer `Mitra Demo.mp4` (summary in section 3) |
| Code reference: sakala-poc | https://github.com/pranay-siddharth-blh/sakala-poc (summary in section 3) |
| Hackathon datasets (3 CSVs) | `https://hackfusion.in/assets/grievance_category_master-BBrN-qEO.csv`, `.../mock_grievance_history-DQoWAPK0.csv`, `.../department_directory-CyhHxWN9.csv` |

### Key numbers from the PRD

- Policy gate: AI path only if `auto_resolution_allowed = true`, not sensitive, not identity-hiding, confidence ≥ 0.85.
- Sensitive / identity-hiding categories in the master: C010, C017, C018, C026, C030 (`auto_resolution_allowed = False`).
- Duplicates: cosine ≥ 0.85 + same category + same locality (or ≤ 1 km) + within 72 h; 0.75–0.85 → suggested to a human.
- SLA alert when breach risk ≥ 0.6, scored every 15 min. Recurrence: ≥ 3 cases, same subcategory + locality, 90 days → C029.
- Priority: `P = 0.40·S + 0.25·U + 0.20·min(1, log10(1+A)/3) + 0.15·R`.
- Latency (p95): reference number < 1 s; text → routed < 8 s; voice → draft < 12 s; console request < 300 ms.
- Load: 100 grievances/min for 10 min, 0 lost. 19 scale and security checks (PRD section 10.5) must pass before the demo.
- History data: 800 cases; 324 of 496 resolved cases (65%) breached their SLA.

---

## 2. Decisions made (and why)

| Date | Decision | Reason |
|---|---|---|
| 23 Dec 2026 | Build **Nivaran AI** (HackFusion PRD) using **Mitra's UX pattern** (voice orb, live pipeline panel, role screens) | The hackathon judges our PRD; Mitra shows a proven, impressive interaction model |
| 23 Dec 2026 | **PRD stack in Docker**: FastAPI + LangGraph + Postgres/pgvector + Redis + Next.js, started with `docker compose up` | Matches the PRD; runs the same on any laptop or Antigravity |
| 23 Dec 2026 | **Local folder only** (no GitHub for now) | Team's choice; move by copying the folder |
| 24 Dec 2026 | **Private GitHub repo** https://github.com/Hemanth123-gen/nivaran-ai (branch `main`) | User asked to put it on GitHub; private because the product handles government grievance data. Supersedes "local folder only" |
| 23 Dec 2026 | **AI provider keys: pending** (team is deciding) | Every AI call goes through one provider layer with a free rule-based fallback, so work is never blocked. Candidates: Gemini, Sarvam, Claude, OpenAI |
| 23 Dec 2026 | Use sakala-poc **only as a pattern reference**; copy no code or data from it | Its README says it is private and contains masked real iPGRS grievance data. Our data comes only from the HackFusion CSVs |

---

## 3. What we learned from the references

### Mitra demo video (Karnataka "Sakala Mitra", 13:47)

- **One voice agent, three roles**: Citizen, Officer, Chief Secretary; a role switcher at the bottom left and a live
  event ticker ("LIVE ACROSS ALL THREE SCREENS") along the bottom.
- **Centre stage**: an animated particle orb with YOU / MITRA level meters, a mode pill (Standby · Live full duplex),
  a big caption of what Mitra is saying, and step chips **Listen → Hear → Understand → Act → Speak**.
- **"Behind your words" panel** (right): the 8 pipeline stages light up as the request moves: Entry, Privacy shield,
  AI understanding, Completion agent, Validate & confirm, Exact-officer routing, Deadlines & reminders, Leadership view.
- **Citizen**: says the problem; Mitra states the category and confidence, asks only for missing details (village
  chips, "share my location"), links to a similar open request, asks "Shall I file it?", shows "My requests".
  Can upload a photo or PDF of a handwritten letter; it is read and turned into the official form.
- **Officer**: "Just in" inbox, case card (AI confidence, reason, officer role, location, linked case) with
  Accept / AI draft ATR / Ask citizen / Return / Reject / Next; voice notes between roles.
- **Chief Secretary**: command view KPIs (open, overdue, escalated, due in 3 days), 7-day clock, departments, busiest
  districts; **charts build while Mitra speaks** (bars, line, donut, map), with an insight sentence.
- Full duplex in English (talk over it), cascade pipeline for the regional language; phone layout at the end.

### sakala-poc repository (FastAPI + SQLite)

- `app/` is the POC: WhatsApp-style citizen channel, officer desk, Chief Secretary dashboard. Pipeline: entry →
  privacy shield (masks phone, Aadhaar, email, card numbers before any AI step) → AI understanding (enum-constrained
  JSON, local model fallback) → completion agent (asks only for missing details) → validate & confirm (duplicates) →
  exact-officer routing → deadlines, reminders, escalation → leadership view.
- `mitra/` is the voice agent over the same pipeline: `/api/turn` (audio or text in → intent → action → words +
  audio out), `/api/events` (server-sent events), closed list of intents (LLM → guided JSON → regex rules fallback),
  `tools.py` executes intents against the API; **every number comes from SQL, never from the model**.
- Provider pattern worth copying: each of brain / speech-to-text / text-to-speech has `auto` mode with a fallback
  chain ending in rules + the browser's own speech, so the demo works with no network.

---

## 4. Architecture (target)

```
Citizen portal (Next.js, voice orb)      Officer console + supervisor dashboard (Next.js)
            │  HTTPS + server-sent events          │
            ▼                                      ▼
        ┌──────────────────────── API gateway (FastAPI) ────────────────────────┐
        │ auth, rate limits, privacy shield, Grievance API (403 guard on AI)     │
        └───────┬───────────────────────────────────────────────┬───────────────┘
                │ grievance.created (Redis Streams)             │
                ▼                                               ▼
   Agent workers (LangGraph)                          SLA monitor (every 15 min)
   Intake → Policy gate (code) → Triage (RAG, duplicates, priority) → Action
                │                                               │
                ▼                                               ▼
   LLM gateway (Gemini / Sarvam / Claude / OpenAI / rules)   Outbox dispatcher → webhooks / n8n / email / WhatsApp (mocked)
                │
   Postgres + pgvector (cases, vectors, hash-chained audit log)  ·  Redis (queue, cache)  ·  Langfuse (traces)
```

### Folder layout (planned)

```
nivaran-ai/
  PROJECT_LOG.md        this file
  docker-compose.yml    db (pgvector), redis, api, worker, web
  .env.example          all settings and keys (copy to .env)
  data/raw/             the 3 HackFusion CSVs
  api/                  FastAPI app, agents, LLM gateway, migrations, tests
  web/                  Next.js app (citizen portal, officer console, dashboard)
  ops/                  k6 load tests, security check scripts
```

---

## 5. Roadmap (step by step)

| Step | Work | Status |
|---|---|---|
| 0 | Project folder and this log; git + private GitHub repo (24 Dec) | Done |
| 1 | Docker skeleton: db (Postgres + pgvector), redis, api (health), web (placeholder); `.env.example` | Done (23 Dec) |
| 2 | Data: download the 3 CSVs, schema + migrations, seed loader (embeddings moved to step 5) | Done (23 Dec) |
| 3 | Grievance API (PRD section 13), 403 guard, hash-chained audit log, outbox | Done (23 Dec) |
| 4 | LLM gateway (provider switch + rule fallback), privacy shield, offline classifier, tracing | Done (23 Dec); Langfuse export waits for keys |
| 5 | Agents in LangGraph: Intake, Policy gate, Triage (RAG, duplicates, priority), Action + worker | Done (23 Dec) |
| 6 | SLA monitor, escalation, recurrence, auto-close | Done (23 Dec) |
| 7 | Web: citizen portal (Mitra-style orb + pipeline panel), officer queue + case detail, supervisor dashboard (match Figma) | Done (23 Dec) |
| 8 | Voice: speech-to-text / text-to-speech adapters (browser first, then the chosen provider) | Browser voice done (23 Dec); server STT/TTS waits for keys |
| 9 | Notifications and webhooks (mock + n8n) | Done (23 Dec); real WhatsApp/SMS/email wait for provider keys; n8n optional via `WEBHOOK_BASE_URL` |
| 10a | Security: sign-in (staff password + one-time code, citizen phone OTP), tokens, private tracking links, rate limits, lockout, security headers | Done (23 Dec) |
| 10b | Verification: scans, k6 load test, worker-crash test, 19 checks from PRD 10.5 | Not started |
| 11 | Three demo scenarios + demo video | Not started |

---

## 6. Rules to follow

- **Design SOP** (team rule for Figma): never close comments without telling the owner; never move screens; no
  "AI-slop" inconsistencies (same typography, colours, spacing, icons, components everywhere); never create new Figma
  files without telling the team first; keep the file clean and named; reuse existing components.
- **Responsible AI** (hackathon hard rules): no automated rejection or liability; sensitive cases never auto-closed;
  holistic priority; full explainability; no fabricated facts. Enforce these **in code**, not only in prompts.
- **Data**: synthetic HackFusion data only. Never put real personal data or API keys in the repo (`.env` is ignored).

---

## 7. How to run (will be filled in as steps finish)

Prerequisites: Docker Desktop, Git. Node and Python are only needed for running parts outside Docker.

On another laptop, first get the code (the repo is private: the owner adds collaborators on GitHub):

```powershell
git clone https://github.com/Hemanth123-gen/nivaran-ai.git
cd nivaran-ai
```

Then, from the project folder:

```powershell
cd C:\Users\gener\Documents\projects\nivaran-ai
copy .env.example .env
docker compose up --build -d
```

Check that it works:

- http://localhost:8000/health returns `"status":"ok"` with `database`, `pgvector` and `redis` all ok.
- http://localhost:3000 shows "Nivaran AI" and the same health box.
- `docker compose ps` lists api, db, redis and web as running (db and redis "healthy").

- http://localhost:8000/categories returns 30 categories; http://localhost:8000/departments returns 20.

Stop with `docker compose down` (add `-v` to also wipe the database). On start-up the API applies any new
migrations and loads the CSVs if the database is empty, so a fresh machine needs no manual database steps.
Manual commands (inside the api container: `docker compose exec api ...`): `python -m app.migrate`,
`python -m app.seed --force` (reload the CSVs).

### Database (step 2)

Migrations are plain SQL files in `api/db/migrations/`, applied in name order and recorded in `schema_migrations`.
**Never edit an applied migration; add a new numbered file instead.**

| Table | Rows | Purpose |
|---|---|---|
| `tenant` | 1 (`nanded`) | Every table has `tenant_id` so one deployment can serve many districts or colleges |
| `department` | 20 | From `department_directory.csv`. All contacts and webhooks are demo values |
| `category_master` | 30 | From `grievance_category_master.csv`. Source of truth for routing, SLA days and the policy gate |
| `grievance_history` | 800 | From `mock_grievance_history.csv`. Generated columns `resolution_days`, `sla_breached`; `embedding vector(384)` filled in step 5 |
| `citizen` | 0 | Phone stored only as a SHA-256 hash; name and phone fields are for encrypted bytes |
| `grievance` | 0 | Live complaints. Reference numbers `GRV-YYYY-NNNNN` from a sequence; status, gate decision, priority, breach risk, embedding |
| `incident` | 0 | Duplicate groups (`INC-…`); grievances link to it but are never merged |
| `action` | 0 | Outbox for webhooks, email and WhatsApp, with idempotency keys and retries |
| `audit_log` | 0 | Append-only and hash-chained: UPDATE / DELETE / TRUNCATE are refused; `SELECT * FROM verify_audit_chain()` returns the first tampered row, or nothing if intact |

### Grievance API (step 3)

Code: `api/app/grievances.py` (endpoints), `workflow.py` (lifecycle rules, pure functions), `actors.py` (who is
calling), `records.py` (audit + outbox writes), `events.py` (Redis Stream), `db.py` (connection pool).
Interactive docs: http://localhost:8000/docs

| Endpoint | Who | What |
|---|---|---|
| `POST /grievances` | citizen | Create a confirmed grievance; returns `citizen_ref` at once and publishes `grievance.created` on the Redis Stream `nivaran:grievance.events` for the agents |
| `GET /grievances/{id or GRV-ref}` | all (officers: own department only) | Case view + timeline; citizens never see internal fields; identity hidden from officers on anonymous / identity-hiding cases |
| `GET /grievances?queue=human_review\|ai_handled\|escalated` | staff | Queues, sorted by SLA deadline; officers and supervisors forced to their own department |
| `PATCH /grievances/{id}/status` | AI, reviewer, officer, supervisor, admin | Status change with optional `version` (stale → 409) |
| `PATCH /grievances/{id}/assignment` | AI, reviewer, supervisor, admin | Category / department / priority / assignee; sets `sla_due_at` from the category |
| `POST /grievances/{id}/dispute` | citizen | Resolved → Reopened, webhook back to the department |
| `POST /grievances/{id}/confirm` | citizen | Resolved → Closed |
| `GET /audit?grievance_id=` | staff | Full audit trail incl. refused attempts and row hashes |

Rules enforced in code (`workflow.py`), each with a rule code in the error:
`NO_REJECTION` (there is no Rejected status), `SENSITIVE_NO_AI_CLOSURE` (AI → Resolved/Closed on a sensitive or
identity-hiding case = 403), `AI_RESOLUTION_NOT_ALLOWED` (AI resolves only gated, auto-resolvable cases),
`SENSITIVE_HUMAN_ROUTING` (AI cannot route into a sensitive category), `OTHER_DEPARTMENT`, `ROLE_NOT_ALLOWED`,
`INVALID_TRANSITION`, `STALE_VERSION`. **Refused attempts are written to the audit log** (`change_refused`), so the
trace shows the AI was stopped. Transitions: Submitted → Under Review / Routed → In Progress → Resolved → Closed
(citizen confirm) or Reopened (citizen dispute) → In Progress. Status changes queue a WhatsApp message to the citizen;
Routed queues a webhook to the department (outbox, idempotent keys).

**Temporary:** callers are identified by headers (`X-Actor-Id`, `X-Actor-Role`, `X-Actor-Department`, `X-Tenant`).
Step 10 replaces this with real sign-in (phone OTP, officer MFA, service token for agents) without touching the rules.

Tests: `docker compose exec api pytest -q` → 22 passed (0.7 s). They run on a separate database `nivaran_test`,
rebuilt on every run, so demo data is never touched. Measured on 100 submissions: p50 5.5 ms, p95 7.2 ms (target
< 1 s); officer queue 8 ms.
### AI layer (step 4) — `api/app/ai/`

| File | What it does |
|---|---|
| `privacy.py` | Masks phone, Aadhaar-like, PAN, card, email, vehicle numbers → `[PHONE_1]` etc. before any model call, trace or log |
| `language.py` | Marathi / Hindi / English detection (script + function words), no model |
| `lexicon.py` | Keywords for all 30 categories in English, Hindi and Marathi; safety-net words (violence, child, self-harm, threat); urgency words. **Add words here when a test misses** |
| `embed.py` | Offline 384-dim embedding (hashed character n-grams). Deterministic, < 1 ms, no download. Thresholds for duplicates are per method (`THRESHOLDS`) |
| `understand.py` | Category + confidence (keywords, sensitive categories weighted ×2, + top-5 similar past cases), taluka / locality / ward, since-days, urgency, missing details and a follow-up question in the citizen's language. With a model key: LLM classifies, rules cross-check, disagreement caps confidence at 0.8 (→ human) |
| `gateway.py` | Providers `gemini`, `anthropic`, `openai`, `sarvam` (keys in `.env`), `LLM_PROVIDER=auto|rules|<name>`, 6 s timeout, next provider on error, prompt-injection-safe prompt. **HTTP adapters are untested until keys arrive** |
| `trace.py` | One trace per run, one span per step with timing; saved to table `agent_run` (migration 005) |
| `../refs.py` | 5-minute cache of Category Master, localities; `similar_history()` = pgvector top-k |

Devanagari keywords match whole words only (a bug where the flood word "पूर" matched inside "अर्धापूर" was found by a
test and fixed). History embeddings are filled automatically at start-up (`backfill_embeddings`).

Measured on 160 held-out history cases: category 100%, routing 100%, 3.5 ms per case. **This flatters the method:
the history texts are template sentences.** A realistic multilingual test set is planned in step 10.
### Agents and worker (step 5)

- `POST /intake/draft` (`api/app/agent_api.py`): the Intake Agent turns the citizen's words + up to 3 follow-up
  answers into a draft (category, department, SLA, taluka, locality, since-days, urgency, missing fields, follow-up
  question in the citizen's language, top similar cases, label "AI-generated, unverified"). Stores only a trace.
- `api/app/agents/pipeline.py` (LangGraph): load → understand (privacy shield, RAG top-5, Intake check) → duplicates
  (same category + place, 72 h, open cases, vector similarity) → priority (PRD formula, `policy.py`) → policy gate →
  act. **Reads use the database; every write goes through the API as AI_SYSTEM**, so the 403 guard, gate check, audit
  and outbox apply. Idempotent (re-runs skip assessed cases). On any failure the case goes to a human ("AI unavailable").
- `api/app/agents/policy.py`: gate rules in order — AI_UNAVAILABLE, SAFETY_NET, NO_CATEGORY, SENSITIVE,
  IDENTITY_HIDING, NO_AUTO_RESOLUTION, LOW_CONFIDENCE (< 0.85), POSSIBLY_SENSITIVE (a sensitive category in the
  alternatives), else ALL_CHECKS_PASSED. Priority counts people affected (one complaint ≈ 4 people, an assumption).
- New API rules: `GATE_NOT_PASSED` (AI cannot route or assign before the gate says ai_path);
  `PATCH /grievances/{id}/assessment` (AI only; records confidence, gate, priority, evidence, embedding);
  `POST /incidents/link` (groups duplicates into `INC-0001`…, never merges).
- `api/app/worker.py` (service `worker`): Redis consumer group `agents`; XAUTOCLAIM reclaims events a crashed worker
  left after 60 s; a 30 s sweep picks up `Submitted` cases whose event was lost. Scale with
  `docker compose up -d --scale worker=3`. Periodic jobs register in `api/app/jobs.py`.

Verified: 42 tests pass, including PRD scenario 1 (Marathi leak → Routed to D002, webhook queued, trace spans),
scenario 2 (Hindi harassment C017 → Under Review, anonymous, not routed by AI), scenario 3 (3 drain complaints →
one incident, 3 references), the safety net, idempotency and vague complaints. Live: a Marathi complaint went from
submission to Routed in 87 ms through the running worker.
### SLA monitor (step 6) — `api/app/sla.py`, job in `api/app/jobs.py`

- Breach risk = P(resolution days > SLA | still open at this age), learned per category from the resolved history,
  shrunk toward the district rate (5 pseudo-cases), odds × department load factor (0.8–1.5), +0.1 if work has not
  started at half time, 1.0 once the deadline passes. Plain frequencies, so each number is explainable; the drivers
  text says e.g. "Water Supply Department has 14 open cases; p80 for Pipeline leakage is 9 days against a 3-day SLA".
- Runs in the worker every `SLA_SCAN_SECONDS` (900 = 15 min; use 60 for demos). Escalates at risk ≥ 0.6 **once at
  most half the SLA or 48 h is left** (added after the live test escalated a brand-new case; most categories breach
  65%+ of the time, so day-one alerts would flood supervisors). Escalation = `escalated` flag + audit row + email to
  `supervisor:<department>` in the outbox, once per case.
- Recurrence: ≥ 3 live cases with the same category + locality in 90 days opens one linked C029 case (channel
  `system`, migration 006), routed by the normal pipeline to D020.
- Auto-close: Resolved for 7 days with no dispute → Closed (`POST /grievances/{id}/auto-close`); never for sensitive
  or identity-hiding cases.
- Backtest (leave-one-out on the 496 resolved history cases): at 24 h before the deadline it alerts on **324 of 324
  breaching cases (recall 100%, precision 85.5%, 55 false alarms)**; at 48 h: recall 100%, precision 79%.
  PRD target was ≥ 70% recall. 47 tests pass.
Data facts checked after loading: 5 gated categories (C010, C017, C018, C026, C030); 324 of 496 resolved cases
(65.3%) breached SLA; 0 history rows whose department differs from the master; 0 sensitive cases closed by AI;
16 talukas, 51 localities; dates Jan 2024 – Oct 2026. **All 800 complaint texts are English**, so Marathi and Hindi
test complaints must be written by us (step 5). The CSVs start with a byte-order mark: read them as `utf-8-sig`.

### Web app (step 7) and browser voice (step 8) — `web/`

Open http://localhost:3000 and pick a role (the selector at the top right switches demo identities; real login is
step 10).

| Page | Who | What it does |
|---|---|---|
| `/` | everyone | Role choice |
| `/citizen` | citizen | Language (मराठी / हिंदी / English) → speak or type → up to 3 follow-up questions → check the AI draft (category, taluka, landmark, anonymous, optional phone) → submit → "Behind your words" shows each agent step with its time |
| `/track/GRV-…` | citizen | Progress, timeline, confirm the fix or dispute it |
| `/officer?queue=human_review / ai_handled / escalated / all` | reviewer, officer | Queues with priority, SLA, "why here" (policy gate reason) |
| `/officer/case/<id>` | reviewer, officer, supervisor | Complaint, AI assessment (confidence, priority, breach risk, gate reason, evidence, duplicates), decision panel, audit trail with hashes, agent trace with each step's output |
| `/supervisor` | supervisor, admin | KPIs, cases most likely to miss SLA (with drivers, Escalate button), departments, hotspot talukas |

Every screen has a live ticker at the bottom (`GET /events`, server-sent events; no complaint text is sent).

- Design tokens in `web/app/globals.css` match the Figma file (colours, spacing, radii, text styles).
- Components: `Orb` (canvas particle sphere: idle, listening, thinking, speaking), `PipelinePanel`, `LiveTicker`,
  `TopBar` / `RoleSwitcher`, `StaffShell` (sidebar with live counts), `Icon`.
- API client `web/lib/api.ts` (sends the demo identity headers), words in 3 languages `web/lib/i18n.ts`.
- Voice (`web/lib/speech.ts`): browser Web Speech API for speech-to-text in mr-IN / hi-IN / en-IN with a microphone
  level meter driving the orb, and `speechSynthesis` to read follow-up questions aloud (Hindi voice used for Marathi
  if the computer has no Marathi voice). Works in Chrome and Edge; Firefox gets "type instead". Server-side Sarvam /
  Gemini speech can be added once keys arrive.
- New API endpoints (`api/app/views_api.py`): `GET /stats/dashboard`, `GET /grievances/{id}/trace` (citizens see
  only step names and times), `GET /events`. Staff case views now include `draft` (evidence, duplicate suggestions,
  safety flags, SLA drivers). A supervisor may escalate only their own department's cases.
- Dev notes: `WATCHPACK_POLLING=true` makes Next.js see new files through the Windows volume; uvicorn has
  `--timeout-graceful-shutdown` and SSE connections end after ~5 minutes (the browser resumes with `Last-Event-ID`)
  so live reload never hangs on open streams.

Known limit: the 800 history texts are English and the offline embedding matches by characters, so Marathi or
Hindi complaints find no close past cases (the console says so instead of showing weak matches). A multilingual
embedding model (needs a key or a local model) fixes this.

### Notifications and webhooks (step 9) — `api/app/dispatch.py`, `api/app/outbox_api.py`

- API changes write side effects to the `action` outbox in the same transaction (work order webhook on Routed,
  "reopened" webhook on dispute, citizen WhatsApp on each status change when a phone was given, supervisor email on
  escalation). The worker's `outbox` job (every 5 s) delivers them; several workers can run it (`SKIP LOCKED`).
- Webhooks are signed: `X-Nivaran-Signature: sha256=HMAC(secret, "<timestamp>.<body>")`, `X-Nivaran-Timestamp`,
  `Idempotency-Key`. Receivers must reject signatures older than 5 minutes and ignore repeated keys.
- Mock department receiver `POST /webhooks/{webhook_id}` does exactly that and records receipts (migration 007).
  To use n8n or a real department system, set `WEBHOOK_BASE_URL` (the webhook id is appended to it).
- Failures retry after 30 s, 60 s, then the row is `dead` (shown in red in the log for a person to handle).
- WhatsApp / SMS / email are simulated (marked sent) until provider keys exist: plug a provider into
  `_send_message` in `dispatch.py`.
- Console page `/outbox` ("Message log", supervisors / reviewers / admins): every message and webhook with status and
  retries. Citizen ids are masked. Settings: `WEBHOOK_SECRET`, `WEBHOOK_TOLERANCE_S`, `OUTBOX_EVERY_S`,
  `OUTBOX_MAX_ATTEMPTS`.

### Sign-in and access control (step 10a) — `api/app/actors.py`, `api/app/auth_api.py`, `api/app/limits.py`

**How to sign in (local demo):** open http://localhost:3000/login. Staff: pick a demo account, password
`DEMO_STAFF_PASSWORD` from `.env` (default `Nivaran@2026`), then the 6-digit code shown on screen. Citizens need no
account: they file, get a private tracking link (`/track/GRV-…?t=…`), and may verify a phone number with a code to
get updates.

- Every request carries `Authorization: Bearer <token>` (JWT, HS256, `JWT_SECRET`; 8 h staff, 24 h citizens). Role,
  department and tenant come only from the token. The old `X-Actor-*` headers work only with `AUTH_MODE=demo`, which
  the automated tests use; the running stack is `jwt`.
- Staff: scrypt-hashed passwords, one-time code (MFA) by screen (demo) or SMS (`OTP_DELIVERY=sms`), lockout for 15 min
  after 5 wrong passwords, same timing for unknown users. Accounts in table `staff_user` (migration 008).
- Citizens: phone OTP (5 codes per number per 15 min, 5 tries per code, single use). Unverified phone numbers are
  ignored, so the system cannot be used to message strangers.
- Complaints: references are sequential, so citizens need their own sign-in or the private tracking token (only its
  SHA-256 is stored). Anyone else gets 404 (the reference's existence is not revealed).
- AI worker: `AGENT_SERVICE_TOKEN` maps to role `ai_system` only; a JWT can never claim `ai_system`.
- Rate limits in Redis (shared by all replicas): complaints 20/h per IP and 10/h per citizen, drafts 120/h per IP,
  sign-in 10 per user and 30 per IP per 15 min, OTP 20/h per IP.
- Headers: API sends nosniff, frame DENY, no-referrer, `Cache-Control: no-store`, CSP `default-src 'none'`; CORS is
  limited to the web origin and needed headers. Web sends a CSP (API is the only connect target), no-referrer (keeps
  tracking tokens out of other sites' logs), and allows the microphone only for itself.
- Not done yet (step 10b or later): Postgres row-level security per tenant, encrypted citizen fields, refresh tokens
  and server-side logout list, real SMS provider.

What runs where (step 1):

| Service | Image / code | Port | Notes |
|---|---|---|---|
| db | `pgvector/pgvector:pg16` | 5432 | Extensions `vector` and `pgcrypto` created by `api/db/init/001_extensions.sql` on first start |
| redis | `redis:7-alpine` | 6379 | Queue and cache (used from step 3) |
| api | `api/` (Python 3.12, FastAPI) | 8000 | Live reload: edit `api/app/*.py` and it restarts. `/health` checks db + Redis |
| web | `web/` (Node 22, Next.js 15, React 19) | 3000 | Dev server with live reload; `node_modules` lives in a Docker volume |

---

## 8. Open questions

- Which AI provider keys will the team use (Gemini, Sarvam, Claude, OpenAI)? Free-tier limits?
- Exact hackathon dates and submission deadline.
- What does the team's own three-agent demo video (Google Drive link in the PRD) show? It needed sign-in and could
  not be read.

---

## Current status

Steps 0–9 and 10a done (23 Dec 2026); step 8 done for browser voice. Staff now sign in (password + one-time code);
citizens file without an account and track with a private link. The whole flow works in the browser: a Marathi
complaint typed by a citizen → follow-up question → draft → agents (42 ms) → reviewer routes → officer resolves →
citizen confirms → closed; supervisor dashboard shows SLA risk. 68 automated tests pass. Still no AI keys: everything
runs on the offline rule-based layer.

## Next step

Step 10b, verification:
1. Security scans: bandit + pip-audit (API), npm audit (web), trivy (images), gitleaks (secrets). Fix what they find.
2. k6 load test (normal, spike, soak) on submit / queue / track, against the PRD latency targets; worker-crash test
   (kill a worker mid-event; the event must be reclaimed).
3. Prompt-injection checks on the intake (offline rules today; full promptfoo suite when an LLM key exists).
4. Multilingual eval set (Marathi / Hindi complaints written by us).
5. Walk through the 19 checks of PRD 10.5 and record pass / fail here.
Then step 11 (demo data, 3 scenarios, demo reset, final log).

---
## Session log

### 23 Dec 2026 — session 1 (Claude Code, desktop app)

- Read the reference repo sakala-poc and watched the Mitra demo video (24 frames sampled); summaries in section 3.
- Team decisions recorded in section 2 (Nivaran in Mitra style, PRD stack in Docker, local folder, keys pending).
- Created this folder and this log. Local git is not set up yet (waiting for the team's OK).
- Step 1: wrote `docker-compose.yml` (db, redis, api, web), `.env.example`, `.gitignore`, the FastAPI app with
  `/health` (`api/app/main.py`, `api/app/config.py`) and a Next.js placeholder page (`web/app/page.tsx`).
  Docker Desktop had to be started first. `docker compose up --build -d` works; health and page checked in a browser.
- AI provider keys are still pending with the team; `.env.example` already has empty slots and a rule-based default.
- Step 2: downloaded the 3 CSVs to `data/raw/` (8.5 KB, 7.7 KB, 243 KB). Wrote migrations 001–003
  (reference tables, operational tables, hash-chained audit log), `api/app/migrate.py` (advisory lock, safe with many
  replicas), `api/app/seed.py` (idempotent upsert) and `GET /categories`, `GET /departments`. The API now migrates and
  seeds on start-up. Verified counts, data rules, the reference-number format, that the audit log refuses edits, and
  that a forced edit is detected (test done inside a rolled-back transaction).
- Step 3: Grievance API (8 endpoints), lifecycle rules in `workflow.py`, migration 004 (assignee, resolved_at,
  closed_at), connection pool, Redis Stream events, outbox writes. 22 tests (unit + end-to-end on `nivaran_test`)
  pass; latency p95 7.2 ms for submissions. Header-based caller identity is a stand-in until step 10.
- Step 4: AI layer in `api/app/ai/` (privacy shield, language detection, trilingual lexicon, offline embedding,
  classifier, provider gateway, tracing), migration 005 (`agent_run`), history embeddings at start-up. 32 tests pass.
- Step 5: intake draft endpoint, assessment + incident endpoints, LangGraph pipeline, policy gate, priority, worker
  service with consumer groups, reclaim and sweep. Fixed during testing: Devanagari landmark words attached to nouns
  ("स्थानकाजवळ"), incident category for human-review cases, "blocked/overflowing" drain keywords. 42 tests pass;
  live complaint routed in 87 ms.
- Step 6: SLA monitor (risk model, escalation window, supervisor email, recurrence C029, auto-close), migration 006,
  job registry moved to `jobs.py` (fixes a duplicate-module bug when running `python -m app.worker`). A PowerShell
  byte-order mark broke migration 006; `migrate.py` now reads files as `utf-8-sig`. 47 tests pass.
- Step 7: web app (5 pages, 6 components, tokens from Figma), read-model API (`views_api.py`), staff `draft` field,
  supervisor department check on escalation. Checked every page in the browser with a full case lifecycle
  (GRV-2026-00002). Fixed during testing: Next.js did not see new folders (polling on), API reload hung on open SSE
  streams (shutdown timeout + short-lived streams), a `scrollIntoView` promise returned from a React effect, landmark
  phrases now extracted ("बस स्थानकाजवळ" instead of "landmark given"), weak evidence hidden. 52 tests pass.
- Step 8 (browser part): Web Speech API voice input in 3 languages with a level meter on the orb; spoken follow-up
  questions. Microphone not testable in the automated browser; test by hand in Chrome or Edge.
- Step 9: outbox dispatcher job (retry with backoff, dead after 3), HMAC-signed webhooks with replay window, mock
  department receiver + migration 007, `/outbox` API and "Message log" page. Demo data: both work orders delivered
  and verified by the receiver. 57 tests pass.
- Step 10a: real sign-in (JWT, staff password + one-time code, citizen phone OTP, agent service token), private
  tracking tokens (migration 008), ownership checks returning 404, Redis rate limits, account lockout, security
  headers on API and web, login page, account menu, phone verification on the citizen draft. A test caught a bug: the
  failed-login counter was rolled back with the error response, so lockout never triggered (fixed by committing first).
  Docker Desktop removed all containers during a pause (volumes and data were kept); `docker compose up -d` restored
  everything. Checked in the browser: staff pages redirect to sign-in, password + code works, a guessed reference shows
  nothing, anonymous filing gives a working private link. 68 tests pass.

### 24 Dec 2026 — session 1 continued

- Wrote the 4-page tech stack document (Claude Doc + `Documents\Nivaran AI - Tech stack.pdf`).
- Put the project under git and pushed it to the private repo https://github.com/Hemanth123-gen/nivaran-ai
  (88 files; no `.env`, build output or keys; `.gitattributes` keeps LF line endings for the Linux containers).
  Rule stays: commit and push only when the team asks.
