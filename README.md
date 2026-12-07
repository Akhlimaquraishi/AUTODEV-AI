# AUTODEV AI

<p align="center">
  <strong>A Local-First AI-Assisted Engineering Workspace</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/React-Frontend-blue?logo=react" />
  <img src="https://img.shields.io/badge/Python-Backend-yellow?logo=python" />
  <img src="https://img.shields.io/badge/FastAPI-API-green?logo=fastapi" />
  <img src="https://img.shields.io/badge/JavaScript-ES6-orange?logo=javascript" />
</p>

<p align="center">
  <a href="https://github.com/Akhlimaquraishi/AUTODEV-AI">GitHub Repository</a>
</p>

---

## Overview

AUTODEV AI is a local-first engineering workspace designed to bring task planning, repository analysis, bug detection, code review, test execution, and GitHub repository access into one interface.

The project combines a React frontend with a FastAPI backend to provide a structured development workflow with user-controlled workspace access and execution approval.

The original Stitch dashboard design is preserved in the root `index.html` file, while the live application is available in the `frontend/` directory.

## Project Preview

![AUTODEV AI Dashboard](screenshots/dashboard.png)

## Key Features

- **Task Planner:** Creates deterministic, structured task plans.
- **Repository Analyzer:** Scans user-selected project folders in read-only mode.
- **Bug Detection:** Identifies potential issues with severity, explanations, and suggested fixes.
- **Code Review:** Reviews selected source files or pasted unified diffs.
- **Test Center:** Detects test commands and requires explicit approval before execution.
- **GitHub Integration:** Lists and selects GitHub repositories using a backend credential.
- **Settings:** Saves application preferences locally.

## Tech Stack

| Technology | Purpose |
|---|---|
| React | Frontend application |
| JavaScript | Frontend functionality |
| Python | Backend development |
| FastAPI | REST API |
| HTML & CSS | Web interface |
| Git & GitHub | Version control and repository hosting |

## System Architecture

```text
          React Frontend
                |
                v
          FastAPI Backend
                |
     +----------+-----------+
     |          |           |
     v          v           v
 Task Planner  Repository  GitHub
               Analyzer    Integration
     |          |
     v          v
 Code Review  Bug Detection
                |
                v
             Test Center
                |
                v
       User-approved Execution
```

## Project Structure

```text
AUTODEV-AI/
│
├── frontend/             # React application
│
├── backend/              # FastAPI backend
│   └── app/               # Backend application modules
│
├── screenshots/          # Project screenshots
│   └── dashboard.png
│
├── index.html             # Original Stitch dashboard
│
└── README.md              # Project documentation
```

## Installation & Setup

### Requirements

- Python 3.10+
- Node.js 20+
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Akhlimaquraishi/AUTODEV-AI.git
cd AUTODEV-AI
```

### 2. Start the Backend

Open PowerShell:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

### 3. Start the Frontend

Open a second terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

The frontend uses `http://localhost:8000` as its default API URL.

To override it, set `VITE_API_URL` in `frontend/.env.local`.

**Important:** Never store provider credentials in frontend environment files.

## GitHub Integration Setup

To enable GitHub repository access, set your token in the backend PowerShell process:

```powershell
$env:GITHUB_TOKEN = "your-token"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Do not commit your token or expose it in frontend files.

GitHub integration currently supports listing and selecting repositories. It does not provide OAuth sign-in, clone repositories, or modify remote repositories.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Backend health check |
| POST | `/tasks` | Create a task |
| GET | `/tasks/{task_id}` | Retrieve task details |
| POST | `/workspaces/select` | Select workspace |
| POST | `/workspaces/analyze` | Analyze workspace |
| POST | `/workspaces/review` | Review selected files |
| POST | `/workspaces/review-diff` | Review unified diff |
| GET | `/workspaces/tests` | Detect available tests |
| POST | `/tasks/{task_id}/run-tests` | Run approved tests |
| GET | `/github/status` | Check GitHub setup |
| GET | `/github/repositories` | List repositories |
| POST | `/github/select` | Select repository |

## Testing & Verification

Run frontend tests:

```powershell
cd frontend
npm.cmd test
npm.cmd run build
```

Run backend tests:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

## Security & Limitations

- Repository scanning is read-only.
- Workspace access requires explicit selection.
- Test execution requires explicit approval.
- Test processes use `shell=False` and have a maximum timeout of 120 seconds.
- Workspace and task state resets when the backend restarts.
- Code review checks are heuristic and are not a complete security audit.
- Code generation and automatic project file modification are not implemented.
- No generated code runs automatically.

## Future Improvements

- AI-powered code generation.
- Advanced code analysis.
- Support for additional programming languages.
- Enhanced automated testing workflows.
- Improved GitHub integration.

*These are planned improvements, not currently implemented features.*

## Author

**Akhlima Quraishi**

- GitHub: [@Akhlimaquraishi](https://github.com/Akhlimaquraishi)
- Project Repository: [AUTODEV AI](https://github.com/Akhlimaquraishi/AUTODEV-AI)

---

<p align="center">
  Built with curiosity, learning, and a passion for software development.
</p>
