# AUTODEV AI

AUTODEV AI is a local-first engineering workspace. The original Stitch dashboard at the repository root (`index.html`) is preserved. The live React application is in `frontend/`; the FastAPI service is in `backend/`.

## Run locally

Requirements: Node.js 20+ and Python 3.10+.

In PowerShell, start the backend:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

If Python is already installed in the project virtual environment, reuse it. In a second terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

The frontend defaults to `http://localhost:8000` for its API. Set `VITE_API_URL` in `frontend/.env.local` to override it. Never put provider credentials in frontend environment files.

## Implemented features

- Task planner returns a deterministic structured plan. It does not call an AI provider or generate code.
- Repository Analyzer only accesses a folder after it is selected in the current backend session. It performs read-only source scanning, skips dependency/build folders, and limits the scan to 5,000 files and 1 MB per file.
- Bug Detection shows relative paths, line numbers, severity, explanations, suggested fixes and confidence. Python syntax parse errors are labeled confirmed parser errors. TODO/FIXME, `eval()`, bare `except` and unconditional `assert False` are heuristic signals and require human verification.
- Code Review lets you select files from the scanned workspace or paste a unified diff. Diff review checks added lines only. These checks are heuristic, not a complete static analyzer or security audit.
- Test Center detects test files, displays the proposed command and working directory, then requires explicit UI confirmation before execution. The API independently requires `approved: true` and an already selected exact workspace. Runs use `shell=False`, return real output, and have a 120-second timeout. Only approve commands from workspaces you trust.
- GitHub displays a setup state when no server credential exists. With `GITHUB_TOKEN` in the FastAPI process environment, it can list and select repositories through GitHub's API. The token is never returned to or stored in the browser. This is not an OAuth sign-in flow and does not clone or modify repositories.
- Settings persist backend URL, theme, approval-prompt detail preference and a 30/60/120-second test timeout choice in local storage. The backend caps execution at 120 seconds and requires explicit approval and a selected workspace.
- Code generation and project file modification are not implemented. No generated code runs automatically.

Set up GitHub credentials only in the backend process environment, for example before starting Uvicorn in PowerShell:

```powershell
$env:GITHUB_TOKEN = "your-token"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Do not commit the token or put it in `frontend/.env.local`.

## API

- `GET /health`
- `POST /tasks` and `GET /tasks/{task_id}`
- `POST /workspaces/select`, `/workspaces/analyze`, `/workspaces/review`, `/workspaces/review-diff`
- `GET /workspaces/tests?path=...` (and `/workspaces/test-command`)
- `POST /tasks/{task_id}/run-tests`
- `GET /github/status`, `GET /github/repositories`, `POST /github/select`

Workspace and task state is in memory and resets when the API restarts. Test command detection supports pytest, npm, Cargo and Go project markers. Verify the preview before approving.

## Verify

```powershell
cd frontend
npm.cmd test
npm.cmd run build
cd ..\backend
.\.venv\Scripts\python.exe -m pytest
```
