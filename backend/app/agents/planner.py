from uuid import uuid4


def plan_task(instruction: str) -> dict:
    """Create a deterministic, reviewable plan; never writes project files."""
    return {
        "id": str(uuid4()),
        "instruction": instruction,
        "status": "planned",
        "plan": [
            {"title": "Inspect repository context", "detail": "Map relevant files and project conventions", "status": "pending"},
            {"title": "Analyze the requested change", "detail": "Identify affected code and potential risks", "status": "pending"},
            {"title": "Prepare reviewable implementation steps", "detail": "Describe changes without applying them", "status": "pending"},
            {"title": "Verify with approved tests", "detail": "Run the detected test suite only after approval", "status": "approval_required"},
        ],
    }
