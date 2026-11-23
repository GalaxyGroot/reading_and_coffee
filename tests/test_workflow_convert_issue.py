from pathlib import Path

import yaml

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "convert-issue.yml"
TEXT = WF.read_text(encoding="utf-8")
DOC = yaml.safe_load(TEXT)


def _runs():
    for job in DOC["jobs"].values():
        for step in job["steps"]:
            if "run" in step:
                yield step["run"]


def test_no_expressions_in_run():
    runs = list(_runs())
    assert runs
    for run in runs:
        assert "${{ inputs." not in run and "${{ env." not in run and "${{" not in run


def test_permissions_exactly_contents_write():
    assert DOC["permissions"] == {"contents": "write"}


def test_single_input_issue_date():
    inputs = DOC[True]["workflow_dispatch"]["inputs"]  # YAML parses `on` as True
    assert list(inputs) == ["issue_date"]


def test_no_secrets():
    assert "secrets." not in TEXT


def test_main_only_and_timeout():
    job = next(iter(DOC["jobs"].values()))
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert job["timeout-minutes"] == 20


def test_source_repo_not_in_workflow():
    assert "Monkfishare" not in TEXT


def test_private_repo_guard():
    job = next(iter(DOC["jobs"].values()))
    assert "github.event.repository.private" in job["if"]


def test_concurrency_serialises_runs():
    assert DOC["concurrency"] == {"group": "convert-issue", "cancel-in-progress": False}


def test_pull_rebase_precedes_push():
    commit = next(r for r in _runs() if "git push" in r)
    assert "git pull --rebase origin main" in commit
    assert commit.index("pull --rebase") < commit.index("git push")


def test_text_check_runs_before_the_commit():
    text = WF.read_text(encoding="utf-8")
    assert "scripts.check_text" in text
    assert text.index("scripts.check_text") < text.index("Commit issue to main")
