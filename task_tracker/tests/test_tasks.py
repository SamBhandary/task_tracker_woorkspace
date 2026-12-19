from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app)


def setup_function() -> None:
    main_module._TASKS.clear()
    main_module._NEXT_ID = 1


def test_health() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_crud_and_404() -> None:
    created = client.post("/api/tasks", json={"title": "Write LangGraph loop"})
    assert created.status_code == 201
    task = created.json()
    task_id = task["id"]
    assert task["status"] == "TODO"

    listed = client.get("/api/tasks")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = client.patch(f"/api/tasks/{task_id}", json={"status": "DONE"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "DONE"

    deleted = client.delete(f"/api/tasks/{task_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/tasks/{task_id}").status_code == 404


def test_validation_422() -> None:
    res = client.post("/api/tasks", json={"title": ""})
    assert res.status_code == 422