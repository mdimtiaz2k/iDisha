# iDisha — AI Career Guidance for Indian Students

> An agentic AI platform that delivers personalised, explainable, and fair career guidance to students in Grades 8–12 across India. Built as a research-grade proof-of-concept addressing 8 identified gaps in the career counselling literature.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Agent Roster](#agent-roster)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Environment Setup](#environment-setup)
  - [Running with Docker](#running-with-docker)
  - [Running Locally (Dev)](#running-locally-dev)
- [Database Migrations](#database-migrations)
- [API Reference](#api-reference)
- [Frontends](#frontends)
- [Research Context](#research-context)
- [Simulation Evaluation](#simulation-evaluation)
- [Security](#security)
- [Seed Accounts](#seed-accounts)

---

## Overview

iDisha guides Indian school students (Grades 8–12) through a structured career assessment journey and delivers personalised recommendations backed by explainable AI:

```
Student Journey
───────────────
OTP Login → Consent (student + parent OTP) → CDMSE Pre-Survey
  → Psychometric Quiz (RIASEC + Big5) → Bilingual Intake Conversation
    → AI Pipeline (Profile → Rank → Explain) → 80% Confidence Gate
      → Counselor Review & Approval → Student Profile + Post-result Chat
        → CDMSE Post-Survey (research evaluation)
```

**Three Research Aims:**

| AIM | Focus | Key Output |
|-----|-------|-----------|
| AIM 1 | Hybrid ML career recommendation | Ranked career clusters with PathScore |
| AIM 2 | Ontology + XAI explainability | 3-type explanations (rule trace, feature attribution, narrative) |
| AIM 3 | Mixed-methods evaluation | CDMSE pre/post, fairness monitoring, simulation eval |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (Next.js 14)                    │
│  Student :3010 │ Counselor :3001 │ Admin :3002                  │
└───────────────────────────┬─────────────────────────────────────┘
                            │ REST API
┌───────────────────────────▼─────────────────────────────────────┐
│                    FastAPI Backend :8000                         │
│                                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌───────────────┐  │
│  │  Auth    │  │ Students │  │ Intake   │  │  Recommend    │  │
│  │  Routes  │  │ Schools  │  │ Profile  │  │  Chat Survey  │  │
│  └──────────┘  └──────────┘  └──────────┘  └───────────────┘  │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │              AI Agent Pipeline (LangGraph)                │  │
│  │  A3 Intake → A7 Profile Builder → A10 Career Ranker      │  │
│  │  → A11 Explanation Agent → A12 Report Agent              │  │
│  │  A18 Post-result Chat (independent)                      │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌───────────────┐  │
│  │PostgreSQL│  │  Redis   │  │  Qdrant  │  │ Rules Engine  │  │
│  │  (main)  │  │(OTP/rate)│  │  (RAG)   │  │ (20 rules)    │  │
│  └──────────┘  └──────────┘  └──────────┘  └───────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Agent Roster

| ID | Agent | Type | Status | Description |
|----|-------|------|--------|-------------|
| A3 | Intake Agent | LangGraph (6 nodes) | Active | Bilingual (EN/HI) adaptive conversation — 4 phases, 15 questions |
| A7 | Profile Builder | LLM + Rule | Active | Normalises all data streams into a student profile vector |
| A10 | Career Ranker | ML (heuristic) | Active | PathScore = 0.4×aptitude + 0.35×interest + 0.25×context across 12 clusters |
| A11 | Explanation Agent | XAI + RAG | Active | Rule trace + feature attribution + contextual narrative via Qdrant |
| A11b | Explainability Verifier | LLM | Active | Embedded self-verification of generated explanations |
| A12 | Report Agent | Template | Active | HTML/PDF career report with parent summary + rule-trace footnotes |
| A13 | Counselor Review | Workflow | Active | Review queue, intake transcript, approval, notes |
| A14 | Fairness Monitor | SQL | Active | 3-axis gap analysis (SES, gender, location); 8pt alert threshold |
| A15 | CDMSE Evaluator | Form | Active | 25-item pre/post career confidence survey |
| A17 | Fairness Scheduler | SQL | Active | Nightly fairness snapshot via `POST /api/v1/admin/fairness-snapshot` |
| A18 | Post-result Chat | LLM | Active | Bilingual follow-up Q&A after recommendations — rec-context grounded |
| A4 | Psychometric Agent | — | Stub | Adaptive RIASEC+Big5 (replaced by quiz route) |
| A5 | Academic Agent | — | Stub | Multi-board normalisation (merged into A7) |
| A6 | SES Agent | — | Stub | SES enrichment (merged into A7) |

**Deferred to Phase 2:** Social media OAuth (A5-social), Random Forest model, real OWL/RDF ontology, WhatsApp Business API, preference adjustment slider (A19).

---

## Tech Stack

### Backend
| Component | Technology |
|-----------|-----------|
| API Framework | FastAPI 0.115 + Uvicorn |
| ORM / DB | SQLAlchemy 2.0 async + PostgreSQL 16 |
| Migrations | Alembic 1.14 |
| Cache / OTP | Redis 7 (asyncio) |
| Vector Store | Qdrant (sentence-transformers all-MiniLM-L6-v2, 384-dim) |
| Agent Framework | LangGraph 0.2 + LangChain 0.3 |
| LLM Primary | Groq `llama-3.3-70b-versatile` |
| LLM Fallback | HuggingFace `Mistral-7B-Instruct-v0.3` |
| Auth | JWT (python-jose) + bcrypt (passlib) |
| Validation | Pydantic v2 |
| Logging | structlog |
| PDF Generation | WeasyPrint (Linux/Mac) → HTML fallback on Windows |

### Frontend
| Component | Technology |
|-----------|-----------|
| Framework | Next.js 14 (App Router) + TypeScript |
| Styling | Tailwind CSS + shadcn/ui |
| Monorepo | Turborepo |
| HTTP Client | Axios |
| State | React hooks (useState, useEffect, useRef) |

### Infrastructure
| Service | Port | Purpose |
|---------|------|---------|
| PostgreSQL | 5433 | Main relational database |
| Redis | 6380 | OTP tokens, rate limiting, session state |
| Qdrant | 6333 | Career knowledge base (RAG) |

---

## Project Structure

```
idisha/
├── apps/
│   ├── student/          # Student-facing Next.js app (:3010)
│   │   └── src/app/
│   │       ├── consent/  # 2-step consent (student + parent OTP)
│   │       ├── pre-survey/
│   │       ├── survey/   # CDMSE 25-item form
│   │       ├── quiz/     # RIASEC + Big5 psychometric quiz
│   │       ├── intake/   # Chat with Disha (bilingual)
│   │       └── profile/  # Recommendations + chat + ratings
│   ├── counselor/        # Counselor console (:3001)
│   │   └── src/app/
│   │       ├── page.tsx  # Review queue + fairness alerts
│   │       └── review/[id]/ # Profile build + approve + transcript
│   └── admin/            # Platform admin (:3002)
│       └── src/app/
│           └── page.tsx  # Schools, agents, pipeline stats
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── aim1/     # intake_agent, profile_builder, pipeline_supervisor,
│   │   │   │             #   report_agent, chat_agent
│   │   │   ├── aim2/     # explanation_agent
│   │   │   └── shared/   # base_agent
│   │   ├── api/routes/   # auth, students, intake, profile, recommend,
│   │   │                 #   quiz, psych, report, survey, chat, admin,
│   │   │                 #   schools, agents
│   │   ├── ml/
│   │   │   └── career_ranker.py   # PathScore + 12 clusters + CARE-Loop stub
│   │   ├── models/       # SQLAlchemy ORM models
│   │   ├── ontology/
│   │   │   ├── career_ontology_rules.json  # 20 rules (hard gates + SES + location)
│   │   │   ├── rules_engine.py
│   │   │   └── seeds/
│   │   │       └── career_clusters.json    # Qdrant KB (12 clusters)
│   │   ├── rag/          # qdrant_setup.py, retriever.py
│   │   └── schemas/
│   ├── alembic/
│   │   └── versions/     # 3 migrations
│   └── scripts/
│       ├── simulation_eval.py   # 500-profile nDCG@3 + ECE + fairness eval
│       ├── seed_admin.py
│       └── seed_demo.py
│
├── docker-compose.yml
├── turbo.json
└── package.json
```

---

## Getting Started

### Prerequisites

- **Docker Desktop** (for Postgres, Redis, Qdrant)
- **Python 3.12+**
- **Node.js 20+** and **npm 10+**
- A **Groq API key** (free at [console.groq.com](https://console.groq.com)) — required for LLM features

### Environment Setup

**1. Copy and configure the backend environment:**

```bash
cp backend/.env.example backend/.env
```

Edit `backend/.env` with your values:

```env
SECRET_KEY=your-random-secret-min-32-chars
DATABASE_URL=postgresql+asyncpg://idisha:idisha_secret@localhost:5433/idisha
REDIS_URL=redis://localhost:6380
QDRANT_URL=http://localhost:6333
QDRANT_COLLECTION=idisha_careers

GROQ_API_KEY=gsk_your_groq_key_here          # Required for LLM features
HUGGINGFACE_API_KEY=hf_your_token_here        # Fallback LLM (optional)

SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your@gmail.com
SMTP_PASSWORD=your_gmail_app_password         # For OTP emails

FRONTEND_STUDENT_URL=http://localhost:3010
FRONTEND_COUNSELOR_URL=http://localhost:3001
FRONTEND_ADMIN_URL=http://localhost:3002
```

**2. Configure each frontend app:**

```bash
# apps/student/.env.local
NEXT_PUBLIC_API_URL=http://localhost:8000

# apps/counselor/.env.local
NEXT_PUBLIC_API_URL=http://localhost:8000

# apps/admin/.env.local
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

### Running with Docker

Start all infrastructure services:

```bash
docker-compose up -d postgres redis qdrant
```

Verify all three are healthy:

```bash
docker-compose ps
```

### Running Locally (Dev)

**Backend:**

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate      # Windows
# source .venv/bin/activate   # Linux/Mac

pip install -r requirements.txt
alembic upgrade head         # Apply all migrations
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The backend auto-seeds the Qdrant career knowledge base (12 clusters) on first startup.

**Seed demo data** (creates admin, counselor, demo school and students):

```bash
python scripts/seed_admin.py
python scripts/seed_demo.py
```

**Frontend (all three apps simultaneously):**

```bash
# From the repo root
npm install
npx turbo dev
```

Apps will be available at:
- Student: http://localhost:3010
- Counselor: http://localhost:3001
- Admin: http://localhost:3002
- Backend API docs: http://localhost:8000/docs

---

## Database Migrations

Migrations are managed with Alembic:

```bash
cd backend

# Apply all pending migrations
alembic upgrade head

# Create a new migration (after model changes)
alembic revision --autogenerate -m "description"

# Rollback one step
alembic downgrade -1
```

**Migration history:**

| Revision | Description |
|----------|-------------|
| `9e040aae90f6` | Initial schema — users, schools, students, recommendations, intake_sessions, student_profiles, audit_logs |
| `a1b2c3d4e5f6` | Pre-survey fields on students |
| `b2c3d4e5f6a7` | Research tables — survey_responses, fairness_snapshots, recommendation_ratings |

---

## API Reference

Base URL: `http://localhost:8000`

Interactive docs: `http://localhost:8000/docs`

### Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/auth/otp/request` | Request OTP (email only; 5/hour rate limit) |
| `POST` | `/api/v1/auth/otp/verify` | Verify OTP → JWT (5 attempt brute-force lockout) |
| `POST` | `/api/v1/auth/admin/login` | Password login for counselor/admin |
| `POST` | `/api/v1/auth/refresh` | Refresh access token |
| `GET`  | `/api/v1/auth/me` | Current user + student_id + profile_stage |
| `PATCH`| `/api/v1/auth/profile` | Update name / change password |

### Student Journey

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/students/{id}/consent` | Record student consent |
| `POST` | `/api/v1/students/{id}/parent-otp/request` | Send parent OTP (email/phone) |
| `POST` | `/api/v1/students/{id}/parent-otp/verify` | Verify parent OTP |
| `PATCH`| `/api/v1/students/{id}/pre-survey` | Save pre-survey (stream, interests, hobbies) |
| `POST` | `/api/v1/survey/{id}` | Submit CDMSE pre/post survey |
| `GET`  | `/api/v1/survey/{id}` | Get student's survey history |
| `GET`  | `/api/v1/quiz/generate` | Generate personalised RIASEC+Big5 quiz |
| `POST` | `/api/v1/psych/assess` | Submit psychometric scores |
| `POST` | `/api/v1/intake/sessions` | Start intake session |
| `POST` | `/api/v1/intake/sessions/{id}/message` | Send message to Disha |
| `GET`  | `/api/v1/intake/sessions/active` | Get active session |

### Recommendations & Profile

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/profile/build` | Run full AI pipeline (counselor/admin) |
| `GET`  | `/api/v1/profile/{id}` | Get student profile |
| `GET`  | `/api/v1/recommend/{id}` | Get recommendations (student: top 3 + approved) |
| `GET`  | `/api/v1/recommend/{id}/total` | Total recommendation count |
| `PATCH`| `/api/v1/recommend/{id}/{rec_id}/approve` | Approve recommendation (counselor+) |
| `POST` | `/api/v1/recommend/{id}/{rec_id}/rate` | Rate recommendation 1-5 stars (student) |
| `POST` | `/api/v1/recommend/{id}/request-more` | Student requests additional options |
| `POST` | `/api/v1/chat/{id}` | Post-result chat with Disha (A18) |
| `GET`  | `/api/v1/report/{id}/download` | Download career report (PDF or HTML) |

### Counselor & Admin

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/api/v1/students` | List students (school-scoped) |
| `GET`  | `/api/v1/intake/counselor/student/{id}/latest` | Student intake transcript |
| `GET`  | `/api/v1/admin/stats` | Platform stats + agent health |
| `GET`  | `/api/v1/admin/fairness-report` | Live fairness gap analysis |
| `POST` | `/api/v1/admin/fairness-snapshot` | Create nightly fairness snapshot |
| `GET`  | `/api/v1/admin/fairness-history` | Historical fairness trend |
| `GET`  | `/api/v1/agents` | Agent registry (18 agents) |

---

## Frontends

### Student App (`apps/student`, port 3010)

| Route | Description |
|-------|-------------|
| `/login` | OTP login |
| `/consent` | 2-step consent (student + optional parent OTP) |
| `/pre-survey` | Stream selection, interest tags, hobbies |
| `/survey?type=pre` | CDMSE pre-assessment (25 Likert items) |
| `/quiz` | AI-generated RIASEC+Big5 psychometric quiz |
| `/intake` | Bilingual chat conversation with Disha |
| `/profile` | Recommendations, RIASEC code, Ask Disha chat, star ratings |
| `/survey?type=post` | CDMSE post-assessment |

### Counselor App (`apps/counselor`, port 3001)

| Route | Description |
|-------|-------------|
| `/` | Review queue with fairness alerts |
| `/review/[id]` | Student review: build profile, view intake transcript, see AI reasoning, approve recs |

### Admin App (`apps/admin`, port 3002)

| Route | Description |
|-------|-------------|
| `/` | Platform overview: schools, students, agent health, pipeline breakdown |

---

## Research Context

iDisha addresses **8 research gaps** across three aims:

**AIM 1 — Hybrid ML Recommendation (GAP 1–4)**
- Stream-aware career matching across 12 clusters using RIASEC, Big5, academic data, and SES context
- PathScore formula: `0.4 × aptitude + 0.35 × interest/psych + 0.25 × contextual`
- CARE-Loop adjustment for undecided students
- 80% profile confidence gate (below threshold → `needs_retake` stage)

**AIM 2 — Ontology + XAI (GAP 5–6)**
- 20-rule ontology with hard gates (NEET requires Biology, JEE requires PCM, SES scholarship flags)
- Three explanation types per recommendation:
  - Rule trace (ontology rule IDs fired/violated)
  - Feature attribution (score_a, score_b, score_c breakdown)
  - Contextual narrative (RAG + LLM, career-cluster-specific)
- Explanation verification embedded in ExplanationAgent (A11b)

**AIM 3 — Mixed-Methods Evaluation (GAP 7–8)**
- CDMSE pre/post survey (Career Decision Making Self-Efficacy, Betz et al.)
- Fairness monitoring: SES × gender × location, alert at >8pt gap
- nightly snapshot storage for longitudinal trend analysis
- Simulation evaluation: 500 synthetic profiles × stream × SES × location

---

## Simulation Evaluation

Run the A15 simulation evaluation script (no live DB needed):

```bash
cd backend
python scripts/simulation_eval.py --n 500 --out scripts/results/sim_eval.json
```

**Latest results (2026-06-05, 500 profiles):**

| Metric | Score | Target | Status |
|--------|-------|--------|--------|
| nDCG@3 | 0.7970 | ≥ 0.70 | PASS |
| ECE (calibration) | 0.1630 | ≤ 0.10 | Needs tuning |
| SES fairness gap | 5.5pt | ≤ 8pt | PASS |
| Gender fairness gap | 0.3pt | ≤ 8pt | PASS |

ECE improvement: tune `confidence_band` thresholds in `backend/app/ml/career_ranker.py` to match observed score distributions.

---

## Security

The platform implements the following security controls:

| Control | Implementation |
|---------|---------------|
| Authentication | JWT (access + refresh tokens); `type` claim validated |
| OTP rate limiting | 5 requests/hour per contact (Redis counter) |
| OTP brute-force lockout | 5 failed attempts → 429 for the OTP window |
| IDOR protection | Student role: ownership check on every resource; Counselor/admin: school-scoped |
| Role enforcement | All write endpoints check `require_role(...)` |
| Magic link expiry | 7-day TTL + single-use (cleared after first login) |
| Input validation | Pydantic v2 on all request bodies; chat 1000-char limit; history 20-message cap |
| Recommendation visibility | Students: top 3 + counselor-approved only; needs_retake blocked server-side |
| Consent | DPDP Act 2023 — timestamp + version stored; parent OTP optional (skip allowed) |

**Known limitations / future hardening:**
- OTP auto-creates user on first verify — consider requiring pre-existing enrollment
- Concurrent counselor approvals can race (no row-level locking on approve)
- WeasyPrint PDF requires GTK on Windows; reports delivered as HTML fallback

---

## Seed Accounts

After running `seed_admin.py` and `seed_demo.py`:

| Role | Email | Password |
|------|-------|----------|
| Platform Admin | admin@idisha.in | admin1234 |
| Demo Counselor | counselor@idisha.in | counselor1234 |

Students log in via OTP (email only in POC; SMS is stubbed).

---

## Career Clusters

The system ranks students across 12 career clusters:

| Cluster | Stream | Entrance |
|---------|--------|---------|
| Computer Science · Systems | PCM (also open via BCA) | JEE / State CET |
| Electrical / Energy Engineering | PCM | JEE / GATE |
| Mechatronics & Embedded Systems | PCM | JEE / State CET |
| Medical · NEET pathway | PCB (Biology required) | NEET UG |
| Biomedical & Life Sciences | PCB | IIT JAM / CSIR-NET |
| Commerce & Finance | Commerce (open via MBA) | CA Foundation / IPMAT |
| Public Policy · Energy & Infra | Any stream | UPSC / State PCS |
| Design & Creative Arts | Any stream | NID / NIFT / NATA |
| Agriculture & Environment | PCB | ICAR AIEEA / IFS |
| Law & Governance | Any stream | CLAT / AILET |
| Teaching & Education | Any stream | CTET / UGC-NET |
| Media & Communication | Any stream | IIMC / FTII |

---

## Contributing

This is a research prototype. Issues and PRs welcome. When contributing:

1. Follow the existing FastAPI route pattern (auth dependency → IDOR check → business logic → commit)
2. Add Pydantic schemas for all request/response bodies
3. School-scope all counselor/admin data access
4. Run `alembic revision --autogenerate` for any model changes
5. Update `IDISHA_GAP_ANALYSIS.md` if closing a documented gap

---

## License

Private research project — IDSIL / iDisha. All rights reserved.
