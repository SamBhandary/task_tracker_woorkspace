from fastapi import FastAPI, HTTPException, Response, status

from app.schemas import TaskCreate, TaskOut, TaskUpdate

app = FastAPI(title="Task Tracker API", version="0.1.0")

_TASKS: dict[int, TaskOut] = {}
_NEXT_ID = 1


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate) -> TaskOut:
    global _NEXT_ID
    task = TaskOut(id=_NEXT_ID, title=payload.title, status=payload.status)
    _TASKS[_NEXT_ID] = task
    _NEXT_ID += 1
    return task


@app.get("/api/tasks", response_model=list[TaskOut])
def list_tasks() -> list[TaskOut]:
    return list(_TASKS.values())


@app.patch("/api/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, payload: TaskUpdate) -> TaskOut:
    existing = _TASKS.get(task_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    updated = existing.model_copy(update={"status": payload.status})
    _TASKS[task_id] = updated
    return updated


@app.delete("/api/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int) -> Response:
    if _TASKS.pop(task_id, None) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)