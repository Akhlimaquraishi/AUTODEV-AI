import ast
import re

from .analyzer import analyze_repository


def review_repository(path, selected_files=None):
    """Return read-only heuristic findings for the selected source tree."""
    findings = analyze_repository(path)["findings"]
    if selected_files:
        selected = set(selected_files)
        findings = [finding for finding in findings if finding["path"] in selected]
    return findings


def review_diff(diff: str):
    """Inspect added diff lines only; findings remain heuristic without full context."""
    findings = []
    current_file = "(diff)"
    line_number = 0
    added_python = {}
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            added_python.setdefault(current_file, [])
        elif line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            line_number = int(match.group(1)) - 1 if match else 0
        elif line.startswith("+") and not line.startswith("+++"):
            line_number += 1
            text = line[1:]
            lower = text.lower()
            if re.search(r"\b(?:todo|fixme)\b", text, re.IGNORECASE):
                findings.append(_diff_finding(current_file, line_number, "info", "TODO/FIXME marker", "Added code contains an unfinished-work marker.", "Resolve the task or link it to a tracked issue."))
            if re.search(r"\beval\s*\(", text):
                findings.append(_diff_finding(current_file, line_number, "high", "Dynamic eval() usage", "Added code evaluates a string as code, which is risky with untrusted input.", "Use explicit parsing or safe dispatch instead."))
            if current_file.endswith(".py"):
                added_python.setdefault(current_file, []).append((line_number, text))
                if re.search(r"\bexcept\s*:", text):
                    findings.append(_diff_finding(current_file, line_number, "medium", "Bare exception handler", "Added code catches all exceptions, including system-exiting exceptions.", "Catch only expected exception types."))
                if re.search(r"\bassert\s+False\b", text):
                    findings.append(_diff_finding(current_file, line_number, "medium", "Unconditional assertion failure", "This added statement always fails when reached.", "Replace it with the intended condition or remove it."))
        elif line.startswith(" ") and current_file.endswith(".py") and added_python.get(current_file):
            line_number += 1
            added_python[current_file].append((line_number, line[1:]))
    # Syntax validation is applied only when the added Python lines form a parseable fragment.
    for filename, lines in added_python.items():
        if not lines:
            continue
        fragment = "\n".join(text for _, text in lines)
        try:
            ast.parse(fragment, filename=filename)
        except SyntaxError as error:
            source_line = lines[min((error.lineno or 1) - 1, len(lines) - 1)][0]
            findings.append(_diff_finding(filename, source_line, "critical", "Possible Python syntax error", error.msg, "Validate this change with the surrounding context and correct the syntax."))
    return findings


def _diff_finding(path, line, severity, title, explanation, suggestion):
    return {"path": path, "line": line, "severity": severity, "title": title, "explanation": explanation, "suggestion": suggestion, "confidence": "heuristic"}
