# AI Study Assistant

A personal, grounded AI tutor built from the **AI Study Assistant Complete Project Blueprint** — taking learners from PDF upload and Retrieval-Augmented Generation (RAG) with verifiable page citations through validated quizzes, evidence-backed weak-topic analytics, rule-based study plans, and a controlled multi-step workflow router.

---

## Key Features

- **Authentication & Multi-Tenant Isolation** — User registration/login with `bcrypt` password hashing and `PyJWT` access tokens. Every SQL query and vector search is strictly scoped to the authenticated `user_id`.
- **PDF Ingestion Pipeline** — Validates file extension, MIME type, PDF magic bytes, size limit, and SHA-256 duplicate hash. Extracts text page by page with **PyMuPDF**, strips repeated headers/footers and page numbers, splits into overlapping chunks with page attribution, tracks processing status (`queued → processing → completed / failed`), and handles empty/scanned/corrupt PDFs gracefully.
- **Embeddings & Vector Retrieval** — Supports **ChromaDB** when installed, with a thread-safe persistent NumPy cosine index fallback (`local-cosine`) for Python versions where ChromaDB wheels aren't available. Embeddings support **Gemini**, **OpenAI**, or deterministic local feature-hashed vectors (zero API key required).
- **Grounded RAG Study Chat** — Retrieves top-k chunks scoped strictly to the user and selected documents, verifies every emitted `[n]` citation against actually retrieved passages (never fabricating page numbers), persists conversation history, and explicitly admits when uploaded material does not contain enough information.
- **Quiz Generation & Answer Evaluation** — Generates MCQ and short-answer questions grounded in document chunks, validates LLM JSON strictly with Pydantic v2 (with retry + deterministic fallback), hides answer keys while taking quizzes, grades MCQs deterministically, and evaluates short answers with formative rubric feedback (*what was correct*, *what is missing*, *suggested correction*).
- **Progress Analytics & Weak-Topic Detection** — Aggregates attempts by topic using accuracy, attempt count, and recency. A topic is only flagged as needing revision after enough attempts (`MIN_ATTEMPTS_FOR_WEAK_TOPIC=3` and `< 65%` accuracy) and displays the evidence behind every signal.
- **Rule-Based Personalized Study Planner** — Transparent scheduler combining confirmed weak topics, user-entered deadlines, daily study time budget, and topic importance into saved `study_plans` and `study_plan_tasks`.
- **Controlled Workflow Router (Stage 5)** — Routes natural-language requests (`classify → route → validate`) across Tutor, Quiz, Evaluator, Progress, and Planner capabilities with explicit execution traces and error handling (uses **LangGraph** when installed, otherwise runs the identical Python state graph).
- **Privacy & External AI Disclosure** — Settings and `/api/health` clearly disclose whether uploaded document excerpts stay local or are sent to Google Gemini / OpenAI.

---

## Architecture

```text
React + Vite + Tailwind Frontend
            │  (/api proxy)
            ▼
       FastAPI Backend  ──► Auth (bcrypt + JWT)
            │
            ├──► PostgreSQL / SQLite (Source of truth: 11 tables)
            ├──► PyMuPDF Extraction → Cleaning → Overlapping Chunking
            ├──► Embedding Service (Gemini / OpenAI / Local)
            ├──► Vector Store (ChromaDB / Local Cosine Index)
            ├──► RAG Chat Service (Grounded prompt + citation check)
            ├──► Quiz & Evaluation Service (Pydantic validation + retry)
            ├──► Progress & Weak-Topic Service
            ├──► Rule-Based Study Planner Service
            └──► Workflow Router (LangGraph / Python state graph)
```

---

## Repository Structure

```text
ai-study-assistant/
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI route handlers (auth, documents, chat, quizzes, progress, study_plans, assistant)
│   │   ├── core/                # config.py, security.py (bcrypt + JWT)
│   │   ├── db/                  # base.py, models.py (all 11 blueprint tables)
│   │   ├── schemas/             # Pydantic v2 request/response & LLM validation schemas
│   │   ├── services/            # document, embedding, vector_store, retrieval, llm, chat, quiz, progress, planner, workflow
│   │   └── main.py              # FastAPI app, CORS, lifespan, /api/health
│   ├── tests/                   # pytest suite (auth, documents, RAG, quiz/progress/planner, IDOR security)
│   ├── main.py                  # Convenience entrypoint shim (`uvicorn main:app`)
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # Layout, StatusBadge, CitationChips, AssistantDrawer
│   │   ├── pages/               # Auth, Dashboard, Documents, Chat, Quiz, Progress, Planner, Settings
│   │   ├── services/api.js      # Centralized API client
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── storage/                     # Local dev uploads & vector index (gitignored)
├── docker-compose.yml           # Optional PostgreSQL 16 service
├── .env.example                 # Safe placeholder environment variables
├── .gitignore
└── README.md
```

---

## Quick Start (Local Development)

### 1. Configure Environment
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
By default, if `DATABASE_URL` is commented out or unset, the backend uses a local SQLite database at `storage/ai_study_assistant.db`. Leave `GEMINI_API_KEY` and `OPENAI_API_KEY` empty to run in **Local Offline Mode**, or add a key to enable Gemini or OpenAI tutoring and embeddings.

To run **PostgreSQL 16** via Docker:
```powershell
docker compose up -d
```

### 2. Run the Backend API
```powershell
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- API Docs (Swagger UI): `http://localhost:8000/docs`
- Health & Privacy Status: `http://localhost:8000/api/health`
- Local Demo Account (when `SEED_DEMO_USER=true`): `student@example.com` / `DemoPass123!`

### 3. Run the React Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` requests to `http://localhost:8000`.

---

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | DB health, vector store backend, AI provider privacy disclosure |
| `POST` | `/api/auth/register` | Create user account and return JWT |
| `POST` | `/api/auth/login` | Authenticate (JSON) and return JWT |
| `POST` | `/api/auth/token` | OAuth2 form login for Swagger UI |
| `GET` | `/api/auth/me` | Current authenticated user |
| `POST` | `/api/documents/upload` | Validate, store, extract, chunk, embed, and index PDF |
| `GET` | `/api/documents` | List current user's documents & processing status |
| `GET` | `/api/documents/{id}` | Document details + chunk preview |
| `GET` | `/api/documents/{id}/chunks` | Inspect all extracted chunks & vector IDs |
| `DELETE` | `/api/documents/{id}` | Delete PDF file, DB records, chunks, and vector entries |
| `POST` | `/api/chat` | Grounded RAG chat with citations & insufficient-context detection |
| `GET` | `/api/conversations` | List saved conversations |
| `GET` | `/api/conversations/{id}` | Load conversation messages |
| `DELETE` | `/api/conversations/{id}` | Delete conversation |
| `POST` | `/api/quizzes/generate` | Generate & validate MCQ + short-answer quiz |
| `GET` | `/api/quizzes` | List user quizzes |
| `GET` | `/api/quizzes/{id}` | Fetch quiz questions (answer keys hidden) |
| `POST` | `/api/quizzes/{id}/submit` | Evaluate answers, store attempt, return explanations |
| `GET` | `/api/quizzes/attempts` | List past attempts |
| `GET` | `/api/quizzes/attempts/{id}` | Review attempt feedback |
| `GET` | `/api/progress/summary` | Overall stats, trends, and evidence-backed weak topics |
| `POST` | `/api/study-plans` | Create rule-based revision schedule |
| `GET` | `/api/study-plans` | List study plans |
| `PATCH` | `/api/study-plans/{plan_id}/tasks/{task_id}` | Update task status (`pending` / `in_progress` / `completed`) |
| `DELETE` | `/api/study-plans/{plan_id}` | Delete study plan |
| `POST` | `/api/assistant/route` | Stage 5 workflow router (`tutor` / `quiz` / `evaluator` / `progress` / `planner`) |

---

## Running Tests

```powershell
python -m pytest backend
```
Tests cover authentication & JWT enforcement, PDF upload validation, header/footer cleaning, duplicate detection, empty/corrupt PDFs, vector deletion, grounded citations, document scoping, insufficient-context refusal, invalid LLM JSON validation/retry, weak-topic minimum-attempt rules, study planner scheduling, workflow routing, and cross-user IDOR isolation.

---

## Current Limitations & Security Notes

- **Scanned / image-only PDFs** are rejected cleanly with a descriptive error (`status="failed"`); OCR is not yet enabled.
- **Local offline mode** uses deterministic hashed-vector embeddings and extractive synthesis (zero external calls). For natural conversational tutoring and richer quiz questions, configure `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env`.
- **Optional dependencies**: `chromadb` and `langgraph` are supported automatically when installed, with clean pure-Python fallbacks built in for environments (such as Python 3.14) where upstream wheels may lag.
- **Production hardening**: Set a strong random `SECRET_KEY`, set `SEED_DEMO_USER=false`, point `DATABASE_URL` to managed PostgreSQL, restrict `CORS_ORIGINS`, and deploy behind HTTPS.
