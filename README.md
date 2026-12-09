# 🧠 Hybrid Student Well-Being Scheduler

A Python-based scheduling engine that generates a balanced weekly plan for students
by combining academics, wellness, and personal habits. V3 adds an AI mentor powered
by Claude that explains your schedule and suggests improvements conversationally.

---

## 🚀 Tech Stack

- Python 3.11+
- Pydantic v2 (data models & validation)
- SQLAlchemy + SQLite (persistence)
- Alembic (database migrations)
- FastAPI + Uvicorn (REST API)
- Typer (CLI)
- Anthropic SDK — claude-sonnet-4-6 (AI mentor + study assistant)
- Pytest (319 tests)

> API calls are mocked in tests — no Anthropic credits needed to run the suite.

---

## 📂 Project Structure

```
proj1/
├── src/
│   ├── models.py          # Pydantic models — Event, Task, WellnessGoal, Preferences
│   ├── engine.py          # Scheduling engine — sleep, events, meals, workouts, study
│   ├── scoring.py         # Balance scorer — rates study / wellness / free time ratio
│   ├── rules.py           # Constraint checks — late study, back-to-back, free time
│   ├── mentor.py          # AI mentor — schedule serialiser, system prompt, Anthropic SDK
│   ├── techniques.py      # Study-technique knowledge base — 13 evidence-rated methods
│   ├── study.py           # Study assistant — notes, flashcards, questions, bundle, video script
│   ├── review.py          # Review scheduling — grades, interval ladder, ease adjustment
│   ├── cli.py             # Typer CLI — schedule generation + interactive mentor chat
│   ├── database/
│   │   ├── models.py      # SQLAlchemy ORM models
│   │   ├── session.py     # Session factory and DB initialisation
│   │   └── crud.py        # CRUD helpers for all entities
│   └── api/
│       ├── schemas.py     # Pydantic request/response schemas
│       ├── main.py        # FastAPI app factory, serves the study page at /
│       ├── static/
│       │   └── study.html # One-page study UI — sign in, decks, due today, grade
│       └── routers/
│           ├── tasks.py   # GET, POST, PATCH, DELETE /tasks
│           ├── events.py  # GET, POST, DELETE /events
│           ├── plans.py   # POST /plans/generate, GET /plans, GET /plans/{id}
│           ├── mentor.py  # POST /mentor/advice
│           └── study.py   # GET /study/techniques, POST /study/generate
├── alembic/               # Database migrations
├── tests/
│   ├── conftest.py            # Shared fixtures and in-memory DB setup
│   ├── test_models.py         # 25 Pydantic model validation tests
│   ├── test_engine.py         # 30 engine unit tests
│   ├── test_integration.py    # 15 scoring and rules integration tests
│   ├── test_api_tasks.py      # 28 tasks API tests
│   ├── test_api_events.py     # 14 events API tests
│   ├── test_api_plans.py      # 19 plans API tests
│   ├── test_mentor.py         # 21 mentor tests (mocked API calls)
│   ├── test_study.py          # 61 study assistant tests (mocked API calls)
│   ├── test_study_review.py   # 60 review-loop tests (persistence, due cards, grading, listing, deleting)
│   ├── test_study_ui.py       # 2 tests that the one-page UI is served and calls the deck routes
│   ├── test_auth_me.py        # 5 tests for GET /auth/me (own row, 401 without a token)
│   └── test_api_ownership.py  # 26 tests that rows stay with the student who owns them
├── alembic.ini
├── scheduler.db           # SQLite database (local, auto-created on first run, not committed)
└── README.md
```

---

## ▶️ Getting Started

### 1. Create & activate virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate     # Mac / Linux
# .venv\Scripts\activate      # Windows
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set the token signing key (the app will not start without it)

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
```

Every access token is signed with this key, and a token says which student it
belongs to. If anyone else knows the key, they can make a token for any account.
The app now refuses to start when the key is missing. Keep it out of git and do
not reuse it between machines.

### 4. Set your Anthropic API key (required for AI mentor)

```bash
export ANTHROPIC_API_KEY=your_key_here
```

### 5. Run database migrations

```bash
alembic upgrade head
```

### 6. Start the API server

```bash
PYTHONPATH=. uvicorn src.api.main:app --reload
```

API live at `http://127.0.0.1:8000`  
Swagger UI at `http://127.0.0.1:8000/docs`  
Study page at `http://127.0.0.1:8000/` — sign in with your email and password,
see your decks, see what is due today and grade a card

### 7. Or use the CLI

```bash
# generate a schedule and print it
PYTHONPATH=. python3 -m src.cli

# with balance score and rule violations
PYTHONPATH=. python3 -m src.cli --score --rules

# generate and open interactive AI mentor chat
PYTHONPATH=. python3 -m src.cli --chat
```

### 7. Run tests

```bash
PYTHONPATH=. pytest tests/ -v
```

---

## 🌐 API Endpoints

> Tasks, events, plans and mentor advice belong to the signed-in student. Those
> endpoints need `Authorization: Bearer <token>`, and another student's row
> answers 404 rather than confirming it exists.

### Auth

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/auth/register` | Create an account and get a token |
| `POST` | `/auth/login` | Sign in and get a token |
| `GET` | `/auth/me` | The signed-in student (`id`, `email`, `created_at`); 401 without a token |

### Tasks

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/tasks/` | Create a task |
| `GET` | `/tasks/` | List all tasks |
| `GET` | `/tasks/{id}` | Get a task by ID |
| `PATCH` | `/tasks/{id}` | Update a task |
| `DELETE` | `/tasks/{id}` | Delete a task |

### Events

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/events/` | Create a fixed event |
| `GET` | `/events/` | List all events |
| `GET` | `/events/{id}` | Get an event by ID |
| `DELETE` | `/events/{id}` | Delete an event |

### Plans

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/plans/generate` | Generate and persist a weekly plan |
| `GET` | `/plans/` | List all plans (summary, no blocks) |
| `GET` | `/plans/{id}` | Get a plan with all blocks |

### Mentor

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/mentor/advice` | Ask the AI mentor a question about a saved plan |

### Study assistant

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/study/techniques` | The evidence-based technique knowledge base (public) |
| `POST` | `/study/generate` | Generate notes, flashcards, questions, an exam bundle or a video script; a flashcard deck is stored under the signed-in student |
| `GET` | `/study/decks` | List **your** decks, newest first, with card and due-today counts |
| `GET` | `/study/decks/{id}/due` | Cards in **your** deck due on or before `?on=YYYY-MM-DD` (default today) |
| `GET` | `/study/due` | Every card due across **all** your decks on or before `?on=YYYY-MM-DD`, each tagged with its deck |
| `POST` | `/study/review` | Grade one of **your** cards (again/hard/good/easy), reschedule it and log the outcome |
| `DELETE` | `/study/decks/{id}` | Delete **your** deck with its cards and review log |

Decks and grades are per student: every deck endpoint needs a bearer token, and
another student's deck answers 404 rather than confirming it exists.
`/study/techniques` stays public.

A deck id is only returned by `/study/generate`, so `GET /study/decks` is how a
client finds its decks again after a restart, and `GET /study/due` answers
"what should I study today?" without any stored ids.

### Health

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Server health check |

---

## 📋 Example Usage

```bash
# tasks, events and plans belong to a student, so log in first
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"your-password"}' \
  | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

# who does this token belong to?
curl http://localhost:8000/auth/me \
  -H "Authorization: Bearer $TOKEN"

# add a task
curl -X POST http://localhost:8000/tasks/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"title":"COMP 232 Quiz","estimated_minutes":120,"priority":5,"due_date":"2099-01-01"}'

# add a fixed event
curl -X POST http://localhost:8000/events/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"name":"Lecture","date":"2026-05-05","start_time":"09:00:00","end_time":"10:00:00","category":"class"}'

# generate a weekly plan from your own tasks and events
curl -X POST http://localhost:8000/plans/generate \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"sleep":7.5,"workouts":4,"meals":3,"block_minutes":60,"break_minutes":15}'

# ask the AI mentor about the plan
curl -X POST http://localhost:8000/mentor/advice \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"question":"How balanced is my schedule this week?"}'

# follow-up question (multi-turn)
curl -X POST http://localhost:8000/mentor/advice \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "question": "Can you move my workouts to mornings?",
    "conversation_history": [
      {"role": "user", "content": "How balanced is my schedule this week?"},
      {"role": "assistant", "content": "Your schedule looks good overall..."}
    ]
  }'

# generate flashcards for a topic — the deck is stored and comes back with ids
curl -X POST http://localhost:8000/study/generate \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"kind":"flashcards","topic":"Enzyme kinetics","count":12}'

# find your decks again after a restart
curl http://localhost:8000/study/decks \
  -H "Authorization: Bearer $TOKEN"

# what is due in that deck today
curl http://localhost:8000/study/decks/1/due \
  -H "Authorization: Bearer $TOKEN"

# everything due across every deck today
curl http://localhost:8000/study/due \
  -H "Authorization: Bearer $TOKEN"

# delete a deck; its cards and review log go with it
curl -X DELETE http://localhost:8000/study/decks/1 \
  -H "Authorization: Bearer $TOKEN"

# grade a card: it is rescheduled and the outcome is logged
curl -X POST http://localhost:8000/study/review \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"card_id":1,"grade":"good","session_minutes":20}'

# generate study notes grounded in a chapter you paste in
curl -X POST http://localhost:8000/study/generate \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "kind": "notes",
    "topic": "Enzyme kinetics",
    "context": "Chapter 4: Michaelis-Menten, inhibition types only."
  }'

# weekly practice questions, or a 10-day exam bundle
curl -X POST http://localhost:8000/study/generate \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"kind":"questions","topic":"Enzyme kinetics","count":14,"days":7}'

curl -X POST http://localhost:8000/study/generate \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"kind":"bundle","topic":"Enzyme kinetics","days":10}'
```

---

## 🧩 Features

**Scheduling engine (V1)**
- 7-day grid starting from the current Monday
- Sleep blocks placed from `latest_end` for `min_sleep_hours_per_day`
- Fixed events placed with overlap detection
- Meals spaced evenly across the day window
- Workouts distributed across the week
- Study blocks fill remaining slots, rotating across tasks by priority and due date
- Balance scorer rates each day and the full week (0.0–1.0)
- Rules engine flags late-night study, back-to-back blocks, and low free time

**API + persistence (V2)**
- Full CRUD for tasks and events via REST API
- Tasks, events and plans are per student: every row belongs to the signed-in account, and another student's row answers 404
- Plans generated from the student's own tasks and events and persisted with all blocks
- In-memory SQLite for isolated test runs
- Swagger UI at `/docs` for interactive exploration

**Study assistant (V4)**
- Five artifacts from one topic: study notes, flashcards, weekly practice questions, exam bundles and video scripts
- Grounded in 13 evidence-rated study techniques (retrieval practice, spaced repetition, interleaving, worked examples with fading, dual coding, SQ3R, and more)
- Explicitly refuses low-utility habits: re-reading, highlighting, verbatim copying, cramming
- Flashcards and practice questions arrive with review dates from an expanding schedule (1, 3, 7, 16, 35 days)
- Practice questions climb Bloom's taxonomy from remember to create
- Video output is a shootable script (scenes, on-screen text, narration, cues), not a rendered file
- `GET /study/techniques` exposes the knowledge base; `--study <kind> --topic <topic>` in the CLI
- Flashcard decks are persisted per student: `GET /study/decks` lists them, and `/study/due` answers "what should I review today?" across all of them, for the owner only
- `POST /study/review` grades a card, moves it along the interval ladder (1, 3, 7, 16, 35 days, stretched or shrunk by an ease factor) and stores every outcome: technique, session minutes, grade, resulting interval
- That outcome log is the training data a personalised plan needs — nothing learns from it yet

**AI mentor (V3)**
- Explains the generated schedule in plain, friendly English
- Suggests specific, actionable balance improvements
- Answers questions about the schedule conversationally
- Suggests adjustments in natural language
- Multi-turn conversation support via history passing
- Accessible via `POST /mentor/advice` and `--chat` CLI flag
- Powered by claude-sonnet-4-6

---

## 🗺️ Roadmap

### V5 — Ideas
- Learn from the stored review outcomes: per-student session length, technique mix and break pattern, so plans adapt to how each student actually studies
- Drop flashcard review sessions into the scheduling engine as real blocks
- Render video scripts to slides or short clips, then export an `.mp4`
- Frontend UI to visualise the weekly grid and flip through cards
- Schedule export to calendar formats (`.ics`)

---

## 👤 Author

Built by **Samuel Zulu** as a portfolio project for practising real-world software engineering.