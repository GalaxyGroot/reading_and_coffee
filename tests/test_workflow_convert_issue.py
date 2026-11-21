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
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert job["timeout-minutes"] == 20


def test_source_repo_not_in_workflow():
    assert "Monkfishare" not in TEXT
