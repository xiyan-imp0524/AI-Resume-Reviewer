# ResumeSignal â€” AI Resume Reviewer

<p align="center">
  <img src="frontend/public/fav.png" alt="ResumeSignal" width="96" height="96" />
</p>

<p align="center">
  <strong>Explainable AI resume review</strong> â€” scores, ATS guidance, keyword gaps, and bullet rewrites<br/>
  against a real job description. Built as a portfolio sample with Next.js + FastAPI + PostgreSQL.
</p>

<p align="center">
  <a href="#screenshots">Screenshots</a> Â·
  <a href="#quick-start-local-no-docker">Quick start</a> Â·
  <a href="#architecture">Architecture</a> Â·
  <a href="#api">API</a>
</p>

---

## Screenshots

![ResumeSignal product UI](shots/product-ui.png)

---

## Maintainers

- **Xiyan** ([@xiyan-imp0524](https://github.com/xiyan-imp0524)) — product & full-stack
- **Leon Lan** ([@leon8875](https://github.com/leon8875)) — reviews & docs

## What it does

Upload a resume (PDF / DOCX / TXT), paste an optional job description, and get:

- **Overall / job match / ATS** scores from a transparent category model (not one opaque LLM number)
- Matched skills and missing keywords
- Prioritized recommendations (Critical / Important / Optional)
- Single-bullet rewrites with before/after
- Markdown export and guest analysis history
- PDF / DOCX downloads for reports, improved resumes, and cover letters

Includes a one-click **Daniel demo** storyline for portfolio walkthroughs.

> This analysis is AI-generated guidance and does not guarantee interviews, employment, or acceptance by applicant tracking systems.

---

## Architecture

```text
Next.js Frontend
      â†“
FastAPI Backend
      â†“
Resume Processing â†’ LLM Provider Adapter â†’ Scoring Engine
      â†“                      â†“
 PostgreSQL           Ollama / OpenAI / Anthropic
      â†“
Storage Adapter â†’ local disk or AWS S3
```

**Env switchable:**

| Knob | Values |
| --- | --- |
| `LLM_PROVIDER` | `ollama` (default), `openai`, `anthropic` |
| `STORAGE_BACKEND` | `local` (default), `s3` |

If the LLM provider is unreachable, the backend falls back to a deterministic mock so demos still work.

---

## Features (MVP)

- Upload PDF / DOCX / TXT resumes
- Paste optional job description + target role / level
- Structured category scores (content, relevance, achievements, skills, readability, ATS)
- Matched skills, missing keywords, prioritized recommendations
- Rewrite a single bullet (before/after)
- Markdown export + analysis history
- PDF / DOCX export for analysis reports, improved resumes, and cover letters
- Delete uploaded resume data
- Guest session via cookie
- Background analysis + polling (avoids proxy timeouts on slow local models)
- Redis/ARQ job queue with progress messages (`QUEUE_BACKEND=redis|inline`)
- Multi-section rewrite workspace with accept/reject into an improved resume version
- Cover letter generator (tone + edit/save) linked to each analysis

---

## Quick start (local, no Docker)

For common local questions, see [docs/LOCAL_DEMO_FAQ.md](docs/LOCAL_DEMO_FAQ.md).


### 1. Backend

```bash
cd backend
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
# Quick local demo without Postgres:
# set DATABASE_URL=sqlite:///./dev.db

uvicorn app.main:app --reload --port 8000
```

Use **Python 3.12+ 64-bit** (or 3.14 64-bit) so `psycopg2-binary` / `greenlet` install from wheels.

### 2. Frontend

```bash
cd frontend
npm install
# API calls use same-origin /api and Next.js rewrites to the backend
# Optional: set API_PROXY_TARGET=http://localhost:8000
npm run dev
```

Open http://localhost:3000

### 3. LLM providers

Copy [`.env.example`](.env.example) and set:

| Variable | Values |
| --- | --- |
| `LLM_PROVIDER` | `ollama` (default), `openai`, `anthropic` |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | e.g. `http://localhost:11434`, `llama3.1` |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | when using OpenAI |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | when using Anthropic |

```bash
ollama pull llama3.1
```

### 4. Storage

| Variable | Values |
| --- | --- |
| `STORAGE_BACKEND` | `local` (default) or `s3` |
| `UPLOAD_DIR` | local folder |
| `AWS_S3_BUCKET`, `AWS_REGION`, keys | required for S3 |

### 5. Job queue (Phase A)

| Variable | Values |
| --- | --- |
| `QUEUE_BACKEND` | `inline` (default â€” FastAPI background tasks) or `redis` |
| `REDIS_URL` | e.g. `redis://localhost:6379/0` |

With Redis:

```bash
# terminal 1 â€” API
uvicorn app.main:app --reload --port 8000

# terminal 2 â€” worker
arq app.worker.WorkerSettings
```

Docker Compose starts `redis` + `worker` automatically when `QUEUE_BACKEND=redis`.

---

## Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: http://localhost:3000
- API: http://localhost:8000/api/health
- Postgres: `localhost:5432`

Optional Ollama service profile:

```bash
docker compose --profile ollama up --build
```

---

## Demo story (Daniel)

1. Open **Try Daniel's demo** on the landing page
2. Upload the prefilled mid-level Python resume
3. Keep the Senior Full-Stack JD (mentions Docker, CI/CD, etc.)
4. Run analysis â€” expect strong Python/FastAPI/AWS matches and missing Docker/CI/CD
5. Rewrite `Developed backend APIs using FastAPI.` into a quantified bullet
6. Export the Markdown report

Sample fixtures live in [`fixtures/`](fixtures/).

---

## API

| Method | Path |
| --- | --- |
| GET | `/api/health` |
| POST | `/api/resumes/upload` |
| GET | `/api/resumes/{id}` |
| DELETE | `/api/resumes/{id}` |
| POST | `/api/job-descriptions` |
| POST | `/api/analyses` |
| GET | `/api/analyses` |
| GET | `/api/analyses/{id}` |
| GET | `/api/analyses/{id}/export` (`?format=md\|pdf\|docx`) |
| GET | `/api/analyses/{id}/rewrite-workspace` |
| GET | `/api/analyses/{id}/improved-resume` |
| GET | `/api/analyses/{id}/improved-resume/export` (`?format=pdf\|docx`) |
| GET | `/api/jobs/{id}` |
| POST | `/api/rewrites` |
| POST | `/api/rewrites/{id}/accept` |
| POST | `/api/rewrites/{id}/reject` |
| POST | `/api/cover-letters` |
| GET | `/api/cover-letters/{id}` |
| PUT | `/api/cover-letters/{id}` |
| GET | `/api/cover-letters/{id}/export` (`?format=pdf\|docx`) |
| GET | `/api/analyses/{id}/cover-letters` |

---

## Scoring model

Backend clamps and sums category scores:

| Category | Max |
| --- | --- |
| Content quality | 25 |
| Job relevance | 25 |
| Achievements | 15 |
| Skills match | 15 |
| Structure / readability | 10 |
| ATS compatibility | 10 |
| **Total** | **100** |

---

## Safety

The system does not score age, gender, race, nationality, religion, photo, marital status, or disability. Sensitive fields are stripped from structured parses.

---

## Tests

```bash
cd backend
pip install -r requirements.txt
pytest
```

---

## Project layout

```text
/
â”œâ”€â”€ frontend/          Next.js App Router + Tailwind
â”œâ”€â”€ backend/           FastAPI + SQLAlchemy + Alembic
â”œâ”€â”€ fixtures/          Demo resume + JD
â”œâ”€â”€ shots/             README screenshots
â”œâ”€â”€ docker-compose.yml
â””â”€â”€ .env.example
```

---

## Stack

- **Frontend:** Next.js 15, TypeScript, Tailwind
- **Backend:** FastAPI, SQLAlchemy, Alembic
- **DB:** PostgreSQL (SQLite supported for quick demos)
- **LLM:** Ollama / OpenAI / Anthropic (env switch)
- **Storage:** Local disk or AWS S3 (env switch)


