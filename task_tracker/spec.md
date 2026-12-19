# Task Tracker API Spec
- Framework: FastAPI + Pydantic v2
- Endpoints:
  - GET /health -> 200 {"status": "ok"}
  - POST /api/tasks -> 201 TaskOut (title: 1..200 chars, status: "TODO" | "DONE")
  - GET /api/tasks -> 200 list[TaskOut]
  - GET /api/tasks/{task_id} -> 200 TaskOut or 404
  - PATCH /api/tasks/{task_id} -> 200 TaskOut or 404
  - DELETE /api/tasks/{task_id} -> 204 or 404
- Rule: Keep tests passing with `pytest -q`.