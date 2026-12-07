import ast
import os
import re
from pathlib import Path

IGNORED = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".next"}
EXTENSIONS = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript", ".rs": "Rust", ".go": "Go", ".java": "Java", ".cs": "C#", ".cpp": "C++", ".c": "C", ".html": "HTML", ".css": "CSS"}
MAX_FILES = 5000
MAX_BYTES = 1_000_000


def source_files(path: Path):
    files = []
    for directory, subdirs, filenames in os.walk(path, followlinks=False):
        subdirs[:] = [name for name in subdirs if name not in IGNORED and not (Path(directory) / name).is_symlink()]
        for filename in filenames:
            item = Path(directory) / filename
            if item.suffix.lower() not in EXTENSIONS:
                continue
            try:
                item.resolve(strict=True).relative_to(path)
            except (OSError, ValueError):
                continue
            files.append(item)
            if len(files) >= MAX_FILES:
                return files
    return files


def _finding(path: str, line: int, severity: str, title: str, explanation: str, suggestion: str, confidence: str = "heuristic"):
    return {"path": path, "line": line, "severity": severity, "title": title, "explanation": explanation, "suggestion": suggestion, "confidence": confidence}


def scan_file(item: Path, root: Path):
    try:
        if item.stat().st_size > MAX_BYTES:
            return []
        content = item.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    relative = item.relative_to(root).as_posix()
    results = []
    for number, line in enumerate(content.splitlines(), 1):
        if re.search(r"\b(?:TODO|FIXME)\b", line, re.IGNORECASE):
            results.append(_finding(relative, number, "info", "TODO/FIXME marker", "A developer marker indicates unfinished work or a known issue.", "Confirm the work is still relevant and track or resolve it."))
        if re.search(r"\beval\s*\(", line):
            results.append(_finding(relative, number, "high", "Dynamic eval() usage", "Evaluating strings as code can enable code injection when input is untrusted.", "Replace dynamic evaluation with an explicit parser or safe dispatch."))
        if item.suffix.lower() == ".py":
            if re.search(r"\bexcept\s*:\s*(?:#.*)?$", line):
                results.append(_finding(relative, number, "medium", "Bare exception handler", "A bare except catches system-exiting exceptions as well as ordinary errors.", "Catch the specific exception types the code can recover from."))
            if re.search(r"\bassert\s+False\b", line):
                results.append(_finding(relative, number, "medium", "Unconditional assertion failure", "This statement always raises AssertionError when executed.", "Remove it or replace it with the intended condition."))
    if item.suffix.lower() == ".py":
        try:
            ast.parse(content, filename=relative)
        except SyntaxError as error:
            results.append(_finding(relative, error.lineno or 1, "critical", "Python syntax error", error.msg, "Correct the syntax at this location before running the module.", "confirmed"))
    return results


def analyze_repository(path: Path) -> dict:
    files = source_files(path)
    languages = sorted({EXTENSIONS[item.suffix.lower()] for item in files})
    findings = []
    for item in files:
        findings.extend(scan_file(item, path))
        if len(findings) >= 200:
            findings = findings[:200]
            break
    return {"file_count": len(files), "languages": languages, "files": [item.relative_to(path).as_posix() for item in files], "findings": findings, "finding_count": len(findings), "scan_limit_reached": len(files) >= MAX_FILES or len(findings) >= 200}
