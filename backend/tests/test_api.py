from fastapi.testclient import TestClient
import pytest
from app.main import app, selected_workspaces, tasks, available_github_repositories
from app.agents.test_runner import run_tests
from unittest.mock import patch

client = TestClient(app)


def setup_function():
    selected_workspaces.clear()
    tasks.clear()
    available_github_repositories.clear()


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_task_plan_is_structured_and_does_not_execute():
    response = client.post("/tasks", json={"instruction": "Review the login flow"})
    assert response.status_code == 200
    assert len(response.json()["plan"]) == 4
    assert response.json()["status"] == "planned"


def test_workspace_must_be_selected_before_analysis(tmp_path):
    response = client.post("/workspaces/analyze", json={"path": str(tmp_path)})
    assert response.status_code == 403


def test_select_and_analyze_workspace(tmp_path):
    source = tmp_path / "main.py"
    source.write_text("# TODO: review\neval('x')", encoding="utf-8")
    before = source.read_bytes()
    assert client.post("/workspaces/select", json={"path": str(tmp_path)}).status_code == 200
    response = client.post("/workspaces/analyze", json={"path": str(tmp_path)})
    assert response.status_code == 200
    assert response.json()["file_count"] == 1
    findings = response.json()["findings"]
    assert len(findings) == 2
    assert findings[0]["path"] == "main.py"
    assert findings[0]["line"] == 1
    assert findings[0]["confidence"] == "heuristic"
    assert source.read_bytes() == before


def test_review_requires_selected_workspace(tmp_path):
    response = client.post("/workspaces/review", json={"path": str(tmp_path)})
    assert response.status_code == 403


def test_test_command_preview_requires_selection(tmp_path):
    response = client.get("/workspaces/test-command", params={"path": str(tmp_path)})
    assert response.status_code == 403


def test_test_command_preview_reports_detected_command(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.get("/workspaces/test-command", params={"path": str(tmp_path)})
    assert response.status_code == 200
    assert response.json() == {"command": ["pytest", "-q"], "available": True, "working_directory": str(tmp_path.resolve()), "test_files": []}


def test_analyzer_skips_symlinked_files_outside_workspace(tmp_path):
    from app.agents.analyzer import analyze_repository

    outside = tmp_path.parent / "outside.py"
    outside.write_text("# TODO outside", encoding="utf-8")
    link = tmp_path / "linked.py"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable")
    result = analyze_repository(tmp_path.resolve())
    assert result["file_count"] == 0
    assert result["findings"] == []


def test_test_runner_rejects_missing_approval(tmp_path):
    try:
        run_tests(tmp_path, approved=False)
        assert False, "Expected explicit approval to be required"
    except PermissionError as error:
        assert "approval" in str(error).lower()


def test_approved_test_runner_uses_shell_false(tmp_path):
    (tmp_path / "package.json").write_text('{"scripts":{"test":"echo test"}}', encoding="utf-8")
    completed = type("Completed", (), {"returncode": 0, "stdout": "passed", "stderr": ""})()
    with patch("app.agents.test_runner.subprocess.run", return_value=completed) as run:
        result = run_tests(tmp_path, approved=True)
    assert result["status"] == "passed"
    assert result["command"] == ["npm.cmd", "test", "--", "--run"]
    assert run.call_args.kwargs["shell"] is False
    assert run.call_args.kwargs["cwd"] == tmp_path
    assert run.call_args.kwargs["timeout"] == 120


def test_task_tests_require_approval(tmp_path):
    task_id = client.post("/tasks", json={"instruction": "Inspect"}).json()["id"]
    response = client.post(f"/tasks/{task_id}/run-tests", json={"approved": False, "workspace_path": str(tmp_path)})
    assert response.status_code == 403


def test_task_tests_run_only_the_approved_selected_workspace(tmp_path):
    task_id = client.post("/tasks", json={"instruction": "Inspect"}).json()["id"]
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    expected = {"status": "passed", "command": ["pytest", "-q"], "output": "2 passed"}
    with patch("app.main.run_tests", return_value=expected) as run:
        response = client.post(f"/tasks/{task_id}/run-tests", json={"approved": True, "workspace_path": str(tmp_path), "timeout_seconds": 60})
    assert response.status_code == 200
    assert response.json() == expected
    run.assert_called_once_with(tmp_path.resolve(), approved=True, timeout_seconds=60)


def test_approved_test_api_returns_real_pytest_output(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_smoke.py").write_text("def test_smoke():\n    assert 2 + 2 == 4\n", encoding="utf-8")
    task_id = client.post("/tasks", json={"instruction": "Run isolated smoke test"}).json()["id"]
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.post(f"/tasks/{task_id}/run-tests", json={"approved": True, "workspace_path": str(tmp_path), "timeout_seconds": 30})
    assert response.status_code == 200
    assert response.json()["status"] == "passed"
    assert "1 passed" in response.json()["output"]


def test_test_timeout_cannot_exceed_backend_limit(tmp_path):
    task_id = client.post("/tasks", json={"instruction": "Inspect"}).json()["id"]
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.post(f"/tasks/{task_id}/run-tests", json={"approved": True, "workspace_path": str(tmp_path), "timeout_seconds": 121})
    assert response.status_code == 422


def test_task_tests_cannot_run_unselected_workspace(tmp_path):
    task_id = client.post("/tasks", json={"instruction": "Inspect"}).json()["id"]
    response = client.post(f"/tasks/{task_id}/run-tests", json={"approved": True, "workspace_path": str(tmp_path)})
    assert response.status_code == 403


def test_analyzer_reports_location_and_confirmed_python_syntax_error(tmp_path):
    source = tmp_path / "broken.py"
    source.write_text("def broken(:\n    pass\n", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    result = client.post("/workspaces/analyze", json={"path": str(tmp_path)}).json()
    finding = next(item for item in result["findings"] if item["confidence"] == "confirmed")
    assert finding["path"] == "broken.py"
    assert finding["line"] == 1
    assert finding["severity"] == "critical"
    assert result["finding_count"] == len(result["findings"])


def test_review_diff_scans_added_lines_only_and_is_read_only(tmp_path):
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,1 +1,2 @@
-eval(old_value)
+safe_call()
+eval(user_input)
"""
    response = client.post("/workspaces/review-diff", json={"path": str(tmp_path), "diff": diff})
    assert response.status_code == 200
    assert response.json()["read_only"] is True
    assert response.json()["findings"][0]["line"] == 2
    assert response.json()["findings"][0]["title"] == "Dynamic eval() usage"


def test_diff_review_requires_selected_workspace(tmp_path):
    assert client.post("/workspaces/review-diff", json={"path": str(tmp_path), "diff": "+eval(x)"}).status_code == 403


def test_code_review_can_be_limited_to_selected_source_files(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "a.py").write_text("# TODO: first", encoding="utf-8")
    (source / "b.py").write_text("eval(user_input)", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.post("/workspaces/review", json={"path": str(tmp_path), "files": ["src/a.py"]})
    assert response.status_code == 200
    assert response.json()["mode"] == "selected-files"
    assert response.json()["files"] == ["src/a.py"]
    assert {item["path"] for item in response.json()["findings"]} == {"src/a.py"}


def test_code_review_rejects_source_file_outside_selected_workspace(tmp_path):
    outside = tmp_path.parent / "private.py"
    outside.write_text("# TODO: outside", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.post("/workspaces/review", json={"path": str(tmp_path), "files": ["../private.py"]})
    assert response.status_code == 400


def test_test_inventory_contains_working_directory_and_detected_files(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_api.py").write_text("def test_ok(): pass", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.get("/workspaces/tests", params={"path": str(tmp_path)})
    assert response.status_code == 200
    assert response.json()["command"] == ["pytest", "-q"]
    assert response.json()["working_directory"] == str(tmp_path.resolve())
    assert response.json()["test_files"] == ["tests/test_api.py"]


def test_nested_python_tests_trigger_pytest_command_detection(tmp_path):
    tests = tmp_path / "tests" / "unit"
    tests.mkdir(parents=True)
    (tests / "test_service.py").write_text("def test_ok(): pass", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.get("/workspaces/tests", params={"path": str(tmp_path)})
    assert response.json()["command"] == ["pytest", "-q"]
    assert response.json()["test_files"] == ["tests/unit/test_service.py"]


def test_npm_project_without_test_script_has_no_test_command(tmp_path):
    (tmp_path / "package.json").write_text('{"scripts":{"build":"vite build"}}', encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.get("/workspaces/tests", params={"path": str(tmp_path)})
    assert response.json()["available"] is False
    assert response.json()["command"] is None


def test_test_inventory_ignores_modules_named_test_runner(tmp_path):
    module = tmp_path / "app" / "agents"
    module.mkdir(parents=True)
    (module / "test_runner.py").write_text("def run_tests():\n    return None\n", encoding="utf-8")
    client.post("/workspaces/select", json={"path": str(tmp_path)})
    response = client.get("/workspaces/tests", params={"path": str(tmp_path)})
    assert response.json()["available"] is False
    assert response.json()["test_files"] == []


def test_github_reports_setup_required_without_server_credential(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    status = client.get("/github/status")
    assert status.status_code == 200
    assert status.json()["connected"] is False
    assert "backend" in status.json()["setup"]
    response = client.get("/github/repositories")
    assert response.status_code == 503
    assert "never sent to the browser" in response.json()["detail"]


def test_github_repository_selection_requires_configured_token_and_known_repo(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    assert client.post("/github/select", json={"full_name": "owner/repo"}).status_code == 404
    available_github_repositories.add("owner/repo")
    assert client.post("/github/select", json={"full_name": "owner/repo"}).json() == {"selected_repository": "owner/repo"}
