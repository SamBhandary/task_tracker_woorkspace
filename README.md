# Task Tracker + AI Test-and-Repair Workflow

A small FastAPI task-tracker API, plus a **LangGraph agent** that reads a
plain-English spec, asks an LLM to write or fix the code, runs the test suite,
and loops until the tests pass or a retry budget is exhausted.

The project demonstrates three things:

1. **Spec-driven development** – the requirements live in a Markdown spec that
   both humans and the agent read.
2. **An agentic control loop** – a stateful graph with conditional edges,
   tool use (git, pytest, file I/O), and bounded self-repair.
3. **Guardrails around LLM output** – the agent can only write to `app/` and
   `tests/`, and it stops after a fixed number of retries.

---

## Architecture

```mermaid
flowchart LR
    S[(spec.md)] --> E[ensure_branch]
    E -->|read app/ and tests/| G[generate_or_repair]
    G -->|LLM returns JSON of file contents| W[(write app/ + tests/ only)]
    W --> P[run_pytest]
    P -->|pass| OK[finish_ok] --> END1((END))
    P -->|fail, retries < 3| G
    P -->|fail, retries >= 3| X[escalate] --> END2((END))
```

| Node | What it does |
|------|--------------|
| `ensure_branch` | Checks out `ai/feature-tasks` in the target repo and loads the current source files into state. |
| `generate_or_repair` | Builds a prompt. First pass = "implement the spec"; later passes = "fix this pytest tail". Calls the LLM with JSON-mode output and writes the returned files. |
| `run_pytest` | Runs `pytest -q` in the target repo and records output, pass/fail, and retry count. |
| `route_after_pytest` | Conditional edge: done, repair again, or escalate. |
| `finish_ok` / `escalate` | Terminal nodes that report success or print the last failure output. |

### Components

```
task_tracker_workspace/
├── workflow/
│   ├── graph.py          # LangGraph agent (the AI part)
│   └── spec.md           # Workflow-level spec notes
├── task_tracker/         # The target application
│   ├── app/
│   │   ├── main.py       # FastAPI routes + in-memory store
│   │   └── schemas.py    # Pydantic models
│   ├── tests/
│   │   └── test_tasks.py # pytest suite (the agent's success criterion)
│   ├── spec.md           # The API contract the agent is asked to satisfy
│   └── pyproject.toml
├── requirements.txt
└── .gitignore            # .env and .venv are excluded from git
```

The agent treats `task_tracker/` as its **target repo** (`TARGET_REPO`). Its
success criterion is simply: `pytest -q` exits 0.

---

## The API

Spec: [`task_tracker/spec.md`](task_tracker/spec.md)

| Method | Path | Response |
|--------|------|----------|
| GET | `/health` | 200 `{"status": "ok"}` |
| POST | `/api/tasks` | 201 `TaskOut` (title 1–200 chars, status `TODO`/`DONE`) |
| GET | `/api/tasks` | 200 `list[TaskOut]` |
| GET | `/api/tasks/{task_id}` | 200 `TaskOut` or 404 |
| PATCH | `/api/tasks/{task_id}` | 200 `TaskOut` or 404 |
| DELETE | `/api/tasks/{task_id}` | 204 or 404 |

Storage is an in-memory dict, which keeps the focus on the agent loop rather
than persistence.

---

## Quick start

### 1. Environment

```bash
# from the workspace root
python3.14 -m venv .venv          # Python >= 3.11 is required by pyproject.toml
source .venv/bin/activate
pip install -r requirements.txt
```

Create `workflow/.env` (git-ignored) with your key:

```bash
OPENROUTER_API_KEY=sk-or-...
TARGET_REPO=task_tracker          # optional; defaults to "."
OPENROUTER_MODEL=openrouter/free  # optional
```

### 2. Run the tests

```bash
cd task_tracker
pytest -q
```

### 3. Run the agent

From the workspace root:

```bash
TARGET_REPO=task_tracker python workflow/graph.py
```

The agent will check out `ai/feature-tasks`, ask the model to change files under
`app/` and `tests/`, run pytest, and retry up to 3 times on failure. Review the
resulting diff with `git diff` before committing; the agent does not commit.

---

## Current status

This is the honest state of the sample, and it is also a good demo of the loop:

- `test_health`, `test_validation_422` pass.
- `test_crud_and_404` **fails**. The spec requires `GET /api/tasks/{task_id}`,
  but `app/main.py` does not implement it, so the request returns 405.
- That gap is exactly what the workflow's generate step targets. Running the
  agent against the current repo should add the endpoint and turn the suite green.

Run `pytest -q` before and after to see the change.

---

## Design decisions

- **LangGraph over a plain loop.** The control flow (generate → test → repair,
  with a bounded retry) is explicit as a graph, which makes it easy to add nodes
  such as a human-approval gate or a lint step later.
- **JSON-mode LLM output.** The model returns `{"files": {path: content}}`. This
  is easy to parse and apply, at the cost of the model rewriting whole files.
- **Path allowlist.** `_write_files` only accepts `app/` and `tests/` paths with
  no `..`, so a bad response cannot touch the workflow code or the git metadata.
- **Bounded repair.** `MAX_RETRIES = 3` caps cost and prevents infinite loops.
- **Spec as the contract.** The same `spec.md` drives both the human-readable
  requirements and the agent prompt.
- **OpenRouter as the model gateway.** Any OpenAI-compatible model can be
  swapped in through `OPENROUTER_MODEL`.

## Known limitations

- **Branch reset.** `ensure_branch` runs `git checkout -B ai/feature-tasks` when
  the current branch differs. `-B` resets an existing branch to the current
  HEAD, so run the agent from `ai/feature-tasks` or a clean branch you do not
  need to keep.
- **Hard-coded generate prompt.** The "generate" prompt names the GET-by-id
  endpoint explicitly. It is not yet a generic "implement the spec" prompt.
- **Whole-file rewrites.** The model returns full file contents, so large files
  risk accidental changes. A diff-based output format would be safer.
- **No commit or human gate.** Changes stay in the working tree until a person
  reviews them.
- **No cost or token accounting.** Each loop iteration makes an LLM call with
  no budget tracking.
- **Test-only success signal.** The agent can only satisfy what the tests check.

## Roadmap

- Generic prompt built from the spec, with the endpoint hard-coding removed.
- Unified-diff output and `git apply` instead of whole-file writes.
- Human-approval node before commit.
- Lint and type-check nodes alongside pytest.
- Persisted run logs (state per node) for evaluation.

## Tech stack

Python 3.14 · FastAPI · Pydantic v2 · pytest · LangGraph · OpenAI SDK
(via OpenRouter) · python-dotenv
