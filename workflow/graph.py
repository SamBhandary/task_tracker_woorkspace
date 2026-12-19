from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from openai import OpenAI

load_dotenv()

REPO_ROOT = Path(os.getenv("TARGET_REPO", ".")).resolve()
MAX_RETRIES = 3
MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)


class GraphState(TypedDict):
    spec: str
    files: dict[str, str]
    test_output: str
    retries: int
    passed: bool
    mode: str  # "generate" | "repair"


def _read_repo_files() -> dict[str, str]:
    targets = ["app/schemas.py", "app/main.py", "tests/test_tasks.py"]
    out: dict[str, str] = {}
    for rel in targets:
        path = REPO_ROOT / rel
        if path.exists():
            out[rel] = path.read_text(encoding="utf-8")
    return out


def _write_files(files: dict[str, str]) -> None:
    allowed_prefixes = ("app/", "tests/")
    for rel, content in files.items():
        if not rel.startswith(allowed_prefixes) or ".." in rel:
            continue
        target = REPO_ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _call_llm_for_files(prompt: str) -> dict[str, str]:
    resp = client.chat.completions.create(
        model=MODEL,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Return ONLY a JSON object with key 'files', where each entry maps "
                    "a relative repo path (app/*.py or tests/*.py) to full updated file text."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    )
    raw = resp.choices[0].message.content or "{}"
    data = json.loads(raw)
    files = data.get("files", {})
    return files if isinstance(files, dict) else {}


def ensure_branch(state: GraphState) -> dict:
    branch = "ai/feature-tasks"
    current = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if current != branch:
        subprocess.run(["git", "checkout", "-B", branch], cwd=REPO_ROOT, check=True)
    return {"files": _read_repo_files(), "retries": 0, "passed": False, "mode": "generate"}


def generate_or_repair(state: GraphState) -> dict:
    files_blob = "\n\n".join(
        f"--- {path} ---\n{content}" for path, content in state["files"].items()
    )
    if state["mode"] == "generate":
        prompt = (
            f"Implement/verify this spec:\n{state['spec']}\n\n"
            f"Current files:\n{files_blob}\n"
            "Add a GET /api/tasks/{task_id} endpoint if missing and keep tests clean."
        )
    else:
        tail = "\n".join(state["test_output"].splitlines()[-80:])
        prompt = (
            f"Fix the failing pytest run for this spec:\n{state['spec']}\n\n"
            f"Pytest tail:\n{tail}\n\n"
            f"Current files:\n{files_blob}"
        )

    updates = _call_llm_for_files(prompt)
    _write_files(updates)
    merged = {**state["files"], **updates}
    return {"files": merged}


def run_pytest(state: GraphState) -> dict:
    proc = subprocess.run(
        ["pytest", "-q"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    output = f"{proc.stdout}\n{proc.stderr}".strip()
    passed = proc.returncode == 0
    retries = state["retries"] if passed else state["retries"] + 1
    return {
        "test_output": output,
        "passed": passed,
        "retries": retries,
        "mode": "repair",
    }


def route_after_pytest(state: GraphState) -> str:
    if state["passed"]:
        return "done"
    if state["retries"] >= MAX_RETRIES:
        return "escalate"
    return "repair"


def finish_ok(state: GraphState) -> dict:
    print("Tests passed on branch ai/feature-tasks.")
    return {}


def escalate(state: GraphState) -> dict:
    print(f"Retries exhausted ({state['retries']}). Last output:\n{state['test_output'][-600:]}")
    return {}


builder = StateGraph(GraphState)
builder.add_node("ensure_branch", ensure_branch)
builder.add_node("generate_or_repair", generate_or_repair)
builder.add_node("run_pytest", run_pytest)
builder.add_node("finish_ok", finish_ok)
builder.add_node("escalate", escalate)

builder.add_edge(START, "ensure_branch")
builder.add_edge("ensure_branch", "generate_or_repair")
builder.add_edge("generate_or_repair", "run_pytest")
builder.add_conditional_edges(
    "run_pytest",
    route_after_pytest,
    {"done": "finish_ok", "repair": "generate_or_repair", "escalate": "escalate"},
)
builder.add_edge("finish_ok", END)
builder.add_edge("escalate", END)

graph = builder.compile()

if __name__ == "__main__":
    spec_text = (REPO_ROOT / "spec.md").read_text(encoding="utf-8")
    graph.invoke({"spec": spec_text})