from pathlib import Path
from threading import Lock
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .agents.analyzer import EXTENSIONS, analyze_repository
from .agents.planner import plan_task
from .agents.reviewer import review_diff, review_repository
from .agents.test_runner import describe_tests, detect_test_command, run_tests

app = FastAPI(title="AUTODEV AI API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
selected_workspaces: set[Path] = set()
tasks: dict[str, dict] = {}
state_lock = Lock()


class WorkspaceRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class TaskRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)


class ApprovalRequest(BaseModel):
    approved: bool
    workspace_path: str = Field(min_length=1, max_length=4096)
    timeout_seconds: int = Field(default=120, ge=10, le=120)


class ReviewRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    diff: str = Field(default="", max_length=200_000)
    files: list[str] = Field(default_factory=list, max_length=100)


class GitHubSelection(BaseModel):
    full_name: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


selected_github_repository: str | None = None
available_github_repositories: set[str] = set()


def canonical_directory(raw: str) -> Path:
    try:
        path = Path(raw).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail="Workspace path does not exist") from error
    if not path.is_dir():
        raise HTTPException(status_code=400, detail="Workspace must be a directory")
    return path


@app.get("/health")
def health():
    return {"status": "ok", "service": "autodev-ai"}


@app.post("/workspaces/select")
def select_workspace(payload: WorkspaceRequest):
    path = canonical_directory(payload.path)
    with state_lock:
        selected_workspaces.add(path)
    return {"path": str(path), "selected": True}


@app.post("/workspaces/analyze")
def analyze_workspace(payload: WorkspaceRequest):
    path = canonical_directory(payload.path)
    with state_lock:
        if path not in selected_workspaces:
            raise HTTPException(status_code=403, detail="Select this workspace before analysis")
    try:
        return analyze_repository(path)
    except OSError as error:
        raise HTTPException(status_code=400, detail="Could not read selected workspace") from error


@app.post("/workspaces/review")
def review_workspace(payload: ReviewRequest):
    path = canonical_directory(payload.path)
    with state_lock:
        if path not in selected_workspaces:
            raise HTTPException(status_code=403, detail="Select this workspace before review")
    try:
        selected_files = []
        for raw_file in payload.files:
            try:
                candidate = (path / raw_file).resolve(strict=True)
                candidate.relative_to(path)
            except (OSError, ValueError, RuntimeError) as error:
                raise HTTPException(status_code=400, detail="Review files must exist inside the selected workspace") from error
            if not candidate.is_file() or candidate.suffix.lower() not in EXTENSIONS:
                raise HTTPException(status_code=400, detail="Review selection must contain supported source files")
            selected_files.append(candidate.relative_to(path).as_posix())
        return {"findings": review_repository(path, selected_files or None), "mode": "selected-files" if selected_files else "workspace", "read_only": True, "files": selected_files}
    except OSError as error:
        raise HTTPException(status_code=400, detail="Could not read selected workspace") from error


@app.post("/workspaces/review-diff")
def review_workspace_diff(payload: ReviewRequest):
    path = canonical_directory(payload.path)
    with state_lock:
        if path not in selected_workspaces:
            raise HTTPException(status_code=403, detail="Select this workspace before review")
    return {"findings": review_diff(payload.diff), "mode": "diff", "read_only": True}


@app.get("/workspaces/tests")
def inspect_workspace_tests(path: str = Query(min_length=1, max_length=4096)):
    workspace = canonical_directory(path)
    with state_lock:
        if workspace not in selected_workspaces:
            raise HTTPException(status_code=403, detail="Select this workspace before inspecting tests")
    return describe_tests(workspace)


@app.get("/workspaces/test-command")
def preview_test_command(path: str = Query(min_length=1, max_length=4096)):
    workspace = canonical_directory(path)
    with state_lock:
        if workspace not in selected_workspaces:
            raise HTTPException(status_code=403, detail="Select this workspace before inspecting its test command")
    return describe_tests(workspace)


def _github_token():
    return os.environ.get("GITHUB_TOKEN", "").strip()


@app.get("/github/status")
def github_status():
    token = _github_token()
    if not token:
        return {"connected": False, "provider": "GitHub", "selected_repository": selected_github_repository,
                "setup": "Set GITHUB_TOKEN in the backend environment and restart FastAPI."}
    request = Request("https://api.github.com/user", headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "AUTODEV-AI"})
    try:
        with urlopen(request, timeout=8) as response:
            account = json.loads(response.read().decode("utf-8"))
        return {"connected": True, "account": account.get("login"), "provider": "GitHub", "selected_repository": selected_github_repository}
    except (HTTPError, URLError, TimeoutError, ValueError) as error:
        code = error.code if isinstance(error, HTTPError) else None
        return {"connected": False, "provider": "GitHub", "selected_repository": selected_github_repository,
                "setup": "GitHub credential could not be verified. Check GITHUB_TOKEN and backend network access.", "error": f"GitHub verification failed (HTTP {code})" if code else "GitHub verification unavailable"}


@app.get("/github/repositories")
def github_repositories():
    token = _github_token()
    if not token:
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in the backend environment; tokens are never sent to the browser.")
    request = Request("https://api.github.com/user/repos?per_page=100&sort=updated", headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "AUTODEV-AI"})
    try:
        with urlopen(request, timeout=10) as response:
            repositories = json.loads(response.read().decode("utf-8"))
        available_github_repositories.clear()
        available_github_repositories.update(repo["full_name"] for repo in repositories)
        return {"repositories": [{"full_name": repo["full_name"], "private": repo["private"], "default_branch": repo["default_branch"]} for repo in repositories]}
    except HTTPError as error:
        raise HTTPException(status_code=502, detail=f"GitHub API rejected the configured credential (HTTP {error.code})") from error
    except (URLError, TimeoutError, ValueError, KeyError) as error:
        raise HTTPException(status_code=502, detail="Could not retrieve repositories from GitHub") from error


@app.post("/github/select")
def select_github_repository(payload: GitHubSelection):
    if not _github_token():
        raise HTTPException(status_code=503, detail="Configure GITHUB_TOKEN in the backend before selecting a repository")
    global selected_github_repository
    if payload.full_name not in available_github_repositories:
        raise HTTPException(status_code=404, detail="Choose a repository returned by the authenticated GitHub account")
    selected_github_repository = payload.full_name
    return {"selected_repository": selected_github_repository}


@app.post("/tasks")
def create_task(payload: TaskRequest):
    instruction = payload.instruction.strip()
    if not instruction:
        raise HTTPException(status_code=422, detail="Instruction cannot be blank")
    task = plan_task(instruction)
    with state_lock:
        tasks[task["id"]] = task
    return task


@app.get("/tasks/{task_id}")
def get_task(task_id: str):
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.post("/tasks/{task_id}/run-tests")
def run_task_tests(task_id: str, payload: ApprovalRequest):
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if not payload.approved:
        raise HTTPException(status_code=403, detail="Explicit approval is required")
    workspace = canonical_directory(payload.workspace_path)
    with state_lock:
        if workspace not in selected_workspaces:
            raise HTTPException(status_code=403, detail="Select this workspace before running tests")
    result = run_tests(workspace, approved=True, timeout_seconds=payload.timeout_seconds)
    return result
