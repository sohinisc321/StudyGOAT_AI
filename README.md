# 🐐 StudyGOAT AI

StudyGOAT AI is a mood-aware study assistant for exam prep. It uses the student's syllabus, available time, mood, and optional feedback to suggest a study load, build a plan, explain the scheduled topics, and draft quiz questions and a follow-up plan.

## What V1.6 does

The React, Vite, and Tailwind frontend calls a FastAPI backend. The backend authenticates the user, validates study inputs, and runs four Google ADK agents with Gemini 2.5 Flash-Lite.

| Stage | Output |
| --- | --- |
| MoodAgent | A pacing recommendation and an explicit light, medium, or heavy study load |
| PlannerAgent | A study plan based on the syllabus, available time, and pacing recommendation |
| TutorAgent | Explanations and answer-free quiz questions for the topics scheduled by PlannerAgent |
| ProgressAgent | A suggested follow-up based on the generated plan, tutoring content, and any feedback supplied in the request |

Each generation uses a fresh in-memory ADK session. Agents hand off outputs through session state, and the API checks all four stage results before saving a completed session through SQLAlchemy to SQLite. Accounts and completed sessions persist in `backend/studygoat.db`. The server creates this file and its tables on first startup. Account history supports listing, viewing, and deleting saved sessions.

| Path | Responsibility |
| --- | --- |
| [`backend/`](backend/) | FastAPI entry point, authentication, validation, request limits, and SQLite persistence |
| [`frontend/`](frontend/) | React app, API client, and frontend tests |
| [`agents/`](agents/), [`pipeline/`](pipeline/), [`runner/`](runner/) | Agent prompts, ADK orchestration, and event handling |
| [`config.py`](config.py) | Gemini model selection, retry options, and ADK privacy settings |
| [`tests/`](tests/) | Offline Python regression tests and opt-in live Gemini tests |

## Quickstart

Use Python 3.14, Node.js 24, and npm 11. The reference versions are **Python 3.14.3**, **Node.js 24.13.1**, and **npm 11.8.0**. The commands below start in the repository root.

```bash
git clone https://github.com/sohinisc321/StudyGOAT_AI.git
cd StudyGOAT_AI
python -m venv venv
source venv/bin/activate
python -m pip install pip==26.3.1
python -m pip install --require-hashes -r backend/requirements.lock
python -m pip check
cp .env.example .env
```

On PowerShell, activate the environment with `.\venv\Scripts\Activate.ps1` and copy the template with `Copy-Item .env.example .env`. If activation is blocked by script policy, use `.\venv\Scripts\python.exe` in place of `python`. Use `npm.cmd` if script policy blocks `npm`.

### Configure signing and generation

Generate a local JWT signing key with the following command and save it as `SECRET_KEY` in `.env`. Keep the key private and out of version control.

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

FastAPI requires an explicit signing key in every environment. It rejects blank keys, keys shorter than 32 UTF-8 bytes after trimming, and the legacy fallback. Generate a random key without surrounding whitespace for new setups. The backend preserves the exact signing bytes of an existing compliant key, including any whitespace. Changing those bytes or moving off the fallback requires users to sign in again. Saved study sessions remain in SQLite.

For a quota-free local setup, leave `GOOGLE_API_KEY` blank in `.env` and clear any exported `GOOGLE_API_KEY` or `GEMINI_API_KEY` from the backend terminal. Health, registration, sign-in, and history work without a Gemini key. Generation requires access to `gemini-2.5-flash-lite`. Google documents that this model requires prior Gemini 2.5 use, so verify eligibility before relying on generation from a new project. [Model lifecycle](https://aistudio.google.com/docs/deprecations#gemini-2.5-flash-models)

### Start the API and web app

Start the API from the repository root.

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [the health endpoint](http://127.0.0.1:8000/) and check for `"status": "ok"`. The [interactive API docs](http://127.0.0.1:8000/docs) list the auth and session routes.

From the repository root in a second terminal, install and start the web app.

```bash
cd frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

Open [the web app](http://localhost:5173). You can create an account, sign in, and open History with generation disabled. The web client currently targets `http://localhost:8000`, and the API permits the local Vite origin on port 5173. See the [frontend guide](frontend/README.md) for build details.

## API behavior and privacy

- **Sign-in.** Registration and login use trimmed, Unicode case-folded email identities after validation. The web app stores the bearer JWT in local storage, verifies it using `/auth/me` when restoring a session, and clears it when that token receives a `401`. Optional display names are trimmed and capped at 100 characters. New passwords require at least eight characters and at most 72 UTF-8 bytes. Login accepts up to 4,096 UTF-8 bytes and preserves the existing bcrypt verification behavior for legacy passwords within that limit.
- **Study inputs.** `POST /sessions/run` expects hours as a decimal string such as `"2.5"`, greater than zero and at most 24. List syllabus topics on separate lines or in a comma-separated line. Quote an entry that contains a comma in a single-line list. The API trims text and limits the exam topic to 200 characters, syllabus to 2,000, and mood and optional prior feedback to 1,000 each.
- **History.** `GET /sessions/history` defaults to 20 results. It accepts a `limit` of 1–100 and an `offset` of 0–10,000. Detail and deletion return the same `404` for a missing session and a session owned by another account.
- **Request limits.** The API caps POST bodies at 64 KiB, including streamed bodies, and rejects oversized requests with `413` before JSON parsing or handler execution. By default, each IPv4 address or IPv6 /64 can attempt 10 logins and five registrations per 60 seconds. When the exact-peer table is full, new peers share bounded overflow quotas. Auth throttling returns `429` with `Retry-After`. Each account can run one generation at a time, with two concurrent generations per API process by default. Busy generation returns `429`. The default generation deadline is 45 seconds, including provider retries. A timeout returns `504`. See [`.env.example`](.env.example) for the configurable defaults.
- **Duplicate submissions.** An identical in-flight submission from the same account returns `409`. Retrying with the same inputs and `Idempotency-Key` replays a recent successful result for up to five minutes while it remains among the process's 64 recent keyed results. Reusing a key with different inputs returns `409`. Failed or timed-out requests can be retried. Use one API worker for app-wide enforcement of these process-local limits and replays.
- **Generation failures.** An unavailable provider or missing credentials return `503`. Invalid or incomplete agent results return `502`. Failed generations do not create history records.
- **Planner–Tutor handoff.** Planner chooses numbered syllabus entries and assigns durations. The backend builds the displayed schedule from those blocks, validates the total time including breaks, and limits distinct scheduled topics to two for light, three for medium, or five for heavy load. An invalid schedule returns `502` before Tutor runs.
- **Private study data.** The API logs operational metadata and disables ADK prompt and response capture. Tutor receives only the labels of the scheduled syllabus entries, with ADK history disabled and no Search tool. Use the syllabus field for academic topics only, since those labels still reach Gemini. The other agents use submitted study inputs for planning. Saved records include study inputs and outputs until deleted. Use synthetic data for demos and treat the SQLite file and its backups as sensitive.

### Upgrade an existing SQLite database

Stop the API and back up `backend/studygoat.db` before upgrading. Startup checks for email collisions under the new identity rule before updating email addresses. If two existing accounts normalize to the same email, startup stops and leaves those accounts and their sessions intact. Resolve the account identities deliberately with their owners before retrying. An ordinary upgrade preserves account IDs, password hashes, active JWTs signed with the same key, and saved study sessions. Users who cannot sign in within the new password limit may need an operator-assisted reset.

Rolling back after email normalization may require restoring the pre-upgrade backup to recover the original stored addresses.

## Verify the baseline

From the repository root, create a fresh virtual environment, install the backend as above, and run the offline Python suite. Run the frontend checks from a fresh install.

```bash
python -m pip install -r requirements-test.txt
python -m pip check
python -m pytest -q -m "not live_gemini"
```

```bash
cd frontend
npm ci
npm run lint
npm test
npm run build
```

The Python suite uses temporary SQLite databases and stubbed Gemini responses. GitHub Actions runs the same offline Python selector and frontend checks. The production bundle is written to `frontend/dist/`. For the environment smoke check, start the API with a local signing key and a blank Gemini key, verify health, and confirm that registration, sign-in, and empty history work. A generation request with valid input and no Gemini credentials should return `503`.

Live Gemini smoke tests may consume quota. Run them only when you intend to use a configured project and have approved the cost. Selecting the marker alone leaves them skipped.

```bash
python -m pytest -q tests/test_agents.py --run-live-gemini
```

See the [offline ADK Workflow and Gemini assessment](docs/adk-workflow-compatibility.md) for the orchestrator recommendation and the limits of offline verification.

### Dependency maintenance

Python direct dependencies live in `requirements.txt` and `backend/requirements.txt`. StudyGOAT currently tests and declares ADK 2.16.0 with Google Gen AI SDK 3.9.0. Regenerate the backend lock from the repository root using uv 0.8.15 when those inputs change. Review the diff and rerun the baseline checks.

```bash
uv pip compile backend/requirements.txt --universal --python-version 3.14 --generate-hashes --no-strip-extras -o backend/requirements.lock
```

Routine installs use the lock and do not require uv. Commit `frontend/package-lock.json` with intentional frontend dependency updates and use `npm ci` for verification.

## Release scope

V1.6 is the local development and portfolio verification baseline.

### Known limitations and future work

- The frontend API URL and backend CORS settings are local defaults. Public hosting needs configurable origins and API URLs, HTTPS, secret management, SQLite backup and migration procedures, and trusted proxy addresses for forwarded client IPs. Public deployments also need ingress limits on connection concurrency and body-read time.
- V1.6 is a single-worker local application. New peers may still be throttled during sustained limiter saturation when their overflow bucket reaches its quota. Account-level throttling, uniform login timing, server-side token revocation, and browser token storage changes are separate work.
- Tutor uses model knowledge and the scheduled topic labels. Grounding requires isolation of approved queries from unrestricted student text. Live model access, schedule format compliance, tutoring quality, latency, and retry behavior require an authorized smoke test.
- ProgressAgent uses the generated plan and tutoring content plus any submitted feedback. Actual completion evidence, further isolation of downstream context, and shorter retention of personal narratives belong to future work.

V2.0 is planned to add post-study check-ins, scored quizzes, persistent learning history, structured agent outputs, bounded provider recovery, and a separately evaluated retrieval component with Tutor citations. ADK Workflow remains the first orchestration candidate after the V1.6 compatibility experiment.
