# 🐐 StudyGOAT AI — Study Like the Greatest Of All Time

A **mood-aware, adaptive multi-agent study assistant** built with Google's Agent Development Kit (ADK) and Gemini 2.5 Flash Lite.

---

## 🧠 What It Does

StudyGOAT AI helps students manage exam prep even on bad days by running a **4-agent sequential pipeline** that:

1. **Understands how you feel** and sets a study load accordingly
2. **Creates a realistic daily plan** based on your mood, syllabus, and time
3. **Tutors you on one key topic** using Google Search for freshness
4. **Suggests tomorrow's plan** based on how today actually went

---

## 🏗️ Architecture

```
User Input (exam, mood, topics, time)
         │
         ▼
  ┌─────────────┐
  │  MoodAgent  │  → validates feelings, sets load: light/medium/heavy
  └──────┬──────┘
         │ mood_summary (session state)
         ▼
  ┌──────────────┐
  │ PlannerAgent │  → creates a structured daily study plan
  └──────┬───────┘
         │ study_plan (session state)
         ▼
  ┌─────────────┐
  │  TutorAgent │  → explains one topic + quiz (uses Google Search)
  └──────┬──────┘
         │ tutoring_block (session state)
         ▼
  ┌───────────────┐
  │ ProgressAgent │  → suggests tomorrow's adjusted plan
  └───────────────┘
         │ tomorrow_plan (session state)
         ▼
   Final Output
```

Each agent's output is stored in **session state** via `output_key`, and downstream agents read it via `{placeholder}` in their instructions — this is how state flows through the pipeline.

---

## 📁 Project Structure

```
studygoat-ai/
├── README.md               ← You are here
├── requirements.txt        ← All Python dependencies
├── .env.example            ← Template for your API key
├── config.py               ← Centralized config (model name, retry settings)
├── main.py                 ← Entry point — run this to start StudyGOAT
│
├── agents/
│   ├── __init__.py         ← Exports all agents cleanly
│   ├── mood_agent.py       ← MoodAgent: emotional awareness + load decision
│   ├── planner_agent.py    ← PlannerAgent: daily schedule builder
│   ├── tutor_agent.py      ← TutorAgent: topic explainer + quiz generator
│   └── progress_agent.py   ← ProgressAgent: tomorrow plan adapter
│
├── pipeline/
│   ├── __init__.py
│   └── studygoat_pipeline.py  ← Wires agents into SequentialAgent
│
├── runner/
│   ├── __init__.py
│   └── run.py              ← Runs the pipeline, handles output display
│
├── utils/
│   ├── __init__.py
│   └── display.py          ← Pretty-prints agent responses to console
│
└── tests/
    ├── __init__.py
    ├── test_agents.py       ← Unit tests for each agent's output structure
    └── sample_inputs.py     ← Reusable test inputs for development
```

---

## 🚀 Quickstart

### 1. Clone and set up

Use Python 3.14, Node.js 24, and npm 11. The reference versions are Python
3.14.3, Node.js 24.13.1, and npm 11.8.0.

```bash
git clone https://github.com/sohinisc321/StudyGOAT_AI.git
cd StudyGOAT_AI
python -m venv venv
source venv/bin/activate       # PowerShell: .\venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r backend/requirements.lock
python -m pip check
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Set `GOOGLE_API_KEY` in `.env` to enable study generation. FastAPI requires
`SECRET_KEY` in every environment. Health, auth, and history are available
without a Gemini key. To generate a signing key for a new installation, run:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Save the output as `SECRET_KEY` in your local `.env` or your hosting secret
settings. Keep the value private. The backend refuses to start if the value is
blank, shorter than 32 UTF-8 bytes after trimming whitespace, or the legacy
fallback. Keep an existing compliant key to preserve current sign-ins. If you
move off the legacy fallback or change a signing key, users need to sign in
again. Saved study sessions remain available after sign-in.

New passwords must be at least eight characters and at most 72 UTF-8 bytes.
Existing bcrypt hashes retain their previous verification behavior so users
with older passwords can still sign in.

### 3. Run it

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite (normally `http://localhost:5173`). Run
`npm run build` from `frontend/` to create the production bundle in `dist/`.
On PowerShell, use `npm.cmd` if script execution policy blocks `npm`.

### Study session input and history limits

The study form accepts a decimal number of hours greater than zero and at
most 24. API clients should send it as a string, such as `"2.5"`. The API trims
text and limits the exam topic to 200 characters, syllabus to 2,000, and mood
and optional previous feedback to 1,000 each.

`GET /sessions/history` defaults to 20 entries. It accepts a `limit` of 1–100
and an `offset` of 0–10,000. Session detail and deletion return the same 404
for a missing session or one owned by another account.

### Request limits and retries

Each client IP can attempt 10 logins and 5 registrations per 60 seconds by
default. A throttled response returns `429` with a `Retry-After` header. If
you deploy behind a reverse proxy, configure Uvicorn to accept forwarded
client addresses only from trusted proxies.

Each account can run one generation at a time and each API process can run
two. Generation has a 45-second deadline, including provider retries. A
full process or account returns `429`, and a timed-out run returns `504`.
The four defaults can be set in `.env` using the names in `.env.example`.

The API returns `409` for an identical in-flight submission from the same
account. To retry after a lost response, send the same `Idempotency-Key`
and study inputs. The API replays a completed result with that key for up to
five minutes while it stays among the process's 64 most recent keyed results.
Reusing a key with different inputs returns `409`. Failed or timed-out runs
can be retried, and the web form retains the key when retrying unchanged
inputs. Counters, active requests, and replay records are process-local and
reset on restart. Run a single worker for these limits to apply across the
whole app.

### Study generation and private inputs

Each request runs the four ADK stages in an isolated in-memory session. The
API saves a study session after all four stages produce valid text in order
and MoodAgent supplies an explicit load decision. Incomplete or invalid runs
return `502`. Missing or unavailable provider credentials return `503`.

The API logs operational metadata such as duration, usage, and safe failure
categories. ADK debug logging and prompt or response capture in traces are
disabled in the API process. The search-enabled TutorAgent receives the
generated plan with verbatim mood and feedback removed, without the original
conversation. The other agents still use the submitted inputs for planning.
Saved study inputs and outputs remain available in the account's SQLite history
until the session is deleted.

### Updating the dependency locks

Python direct dependencies are declared in `requirements.txt` and
`backend/requirements.txt`. After editing them, regenerate the lock from the
repository root with uv 0.8.15 and review the diff:

```bash
uv pip compile backend/requirements.txt --universal --python-version 3.14 --generate-hashes --no-strip-extras -o backend/requirements.lock
```

uv is needed only for regenerating the Python lock. Use `npm ci` for routine
frontend installs and commit `frontend/package-lock.json` with intentional
dependency updates.

### Running tests

After installing `backend/requirements.lock`, install the test dependencies and
run the offline suite from the repository root:

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q
```

The offline tests use temporary SQLite databases, a test signing key, and a
stubbed Gemini model. They require no provider credentials. GitHub Actions
runs the offline suite, the frontend auth tests, and the frontend production
build. To run the browser API client tests with Node, run `npm test` from
`frontend/` after `npm ci`.

See the [offline ADK Workflow and Gemini compatibility assessment](docs/adk-workflow-compatibility.md)
for the orchestration comparison and model access requirements.

To intentionally run the live Gemini smoke tests, export `GOOGLE_API_KEY` in
your terminal and pass the option below. These tests may consume API quota.
Selecting the `live_gemini` marker alone leaves the tests skipped.

```bash
python -m pytest -q tests/test_agents.py --run-live-gemini
```

---

## ⚙️ Key Concepts Used

| Concept | Where |
|---|---|
| Multi-agent system | `pipeline/studygoat_pipeline.py` |
| Sequential orchestration | `SequentialAgent` wrapping all 4 agents |
| Session state / memory | `output_key` + `{placeholder}` in instructions |
| Tool use | `google_search` in `TutorAgent` |
| Execution and privacy | `InMemoryRunner.run_async` in `runner/run.py` |
| Retry logic | `HttpRetryOptions` in `config.py` |

---

## 🔮 Planned Features

- [ ] Persistent storage across days (SQLite or file-backed)
- [ ] Google Calendar integration for scheduling blocks
- [ ] Quiz answer validation (automated scoring)
- [ ] Web UI with Streamlit
- [ ] Multi-subject tracking across exam season
