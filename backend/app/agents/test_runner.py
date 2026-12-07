import os
import shutil
import subprocess
import ast
import json
import importlib.util
import sys
from pathlib import Path


def is_python_test_file(candidate: Path, workspace: Path) -> bool:
    try:
        candidate.resolve(strict=True).relative_to(workspace.resolve(strict=True))
        if not candidate.is_file():
            return False
        if candidate.stat().st_size > 1_000_000:
            return False
        tree = ast.parse(candidate.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError, RuntimeError):
        return False
    return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_") for node in ast.walk(tree))


def detect_test_command(path: Path):
    tests_dir = path / "tests"
    candidates = list(path.glob("test_*.py")) + list(path.glob("*_test.py"))
    if tests_dir.is_dir():
        candidates.extend(tests_dir.rglob("test_*.py"))
        candidates.extend(tests_dir.rglob("*_test.py"))
    has_python_tests = any(is_python_test_file(item, path) for item in candidates)
    if (path / "pytest.ini").exists() or (path / "pyproject.toml").exists() or has_python_tests:
        return ["pytest", "-q"]
    if has_npm_test_script(path):
        return ["npm.cmd" if os.name == "nt" else "npm", "test", "--", "--run"]
    if (path / "Cargo.toml").exists():
        return ["cargo", "test"]
    if (path / "go.mod").exists():
        return ["go", "test", "./..."]
    return None


def has_npm_test_script(path: Path) -> bool:
    try:
        manifest = path / "package.json"
        if manifest.stat().st_size > 1_000_000:
            return False
        package = json.loads(manifest.read_text(encoding="utf-8"))
        return isinstance(package.get("scripts"), dict) and bool(package["scripts"].get("test"))
    except (OSError, ValueError, AttributeError):
        return False


def describe_tests(path: Path):
    command = detect_test_command(path)
    files = []
    patterns = ("test_*.py", "*_test.py", "*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx", "*.test.js", "*.spec.js")
    for directory, subdirs, filenames in os.walk(path, followlinks=False):
        subdirs[:] = [name for name in subdirs if name not in {".git", ".venv", "venv", "node_modules", "dist", "build", "__pycache__"}]
        folder = Path(directory)
        for pattern in patterns:
            for candidate in folder.glob(pattern):
                try:
                    candidate.resolve(strict=True).relative_to(path)
                except (OSError, ValueError):
                    continue
                if candidate.suffix == ".py":
                    if not is_python_test_file(candidate, path):
                        continue
                files.append(candidate.relative_to(path).as_posix())
                if len(files) >= 500:
                    break
    return {"command": command, "available": command is not None, "working_directory": str(path), "test_files": sorted(set(files))[:500]}


def executable_command(command, workspace: Path | None = None):
    """Resolve Python and npm launchers without using a shell."""
    if command and command[0] == "pytest":
        if workspace is not None:
            candidates = (workspace / ".venv" / "Scripts" / "python.exe", workspace / ".venv" / "bin" / "python")
            python = next((candidate for candidate in candidates if candidate.is_file()), None)
            if python is not None:
                return [str(python), "-m", "pytest", *command[1:]]
        if shutil.which("pytest") is None and importlib.util.find_spec("pytest") is not None:
            return [sys.executable, "-m", "pytest", *command[1:]]
    if os.name != "nt" or not command or command[0] != "npm.cmd":
        return command
    node = shutil.which("node")
    npm_cmd = shutil.which("npm.cmd")
    if not node or not npm_cmd:
        return command
    candidates = (
        Path(npm_cmd).resolve().parent / "node_modules" / "npm" / "bin" / "npm-cli.js",
        Path(node).resolve().parent / "node_modules" / "npm" / "bin" / "npm-cli.js",
    )
    npm_cli = next((candidate for candidate in candidates if candidate.is_file()), None)
    if npm_cli is None:
        return command
    return [node, str(npm_cli), *command[1:]]


def run_tests(path: Path, approved: bool, timeout_seconds: int = 120):
    if not approved:
        raise PermissionError("Explicit approval is required to run tests")
    command = detect_test_command(path)
    if command is None:
        return {"status": "unavailable", "command": None, "output": "No supported test configuration detected."}
    try:
        timeout_seconds = max(10, min(int(timeout_seconds), 120))
        result = subprocess.run(executable_command(command, path), cwd=path, shell=False, capture_output=True, text=True, timeout=timeout_seconds, check=False)
        output = (result.stdout + "\n" + result.stderr).strip()[-12000:]
        return {"status": "passed" if result.returncode == 0 else "failed", "command": command, "output": output}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"status": "error", "command": command, "output": str(error)[:1000]}
