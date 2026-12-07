from pathlib import Path

import yaml

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "wallpapers.yml"
TEXT = WF.read_text(encoding="utf-8")
DOC = yaml.safe_load(TEXT)
ON = DOC[True]  # YAML parses `on` as True
JOB = DOC["jobs"]["wallpapers"]


def step(name):
    return next(s for s in JOB["steps"] if s.get("name") == name)


def test_runs_every_24_hours_after_the_quote_feed_changes_and_by_hand():
    assert len(ON["schedule"]) == 1
    minute, hour, *rest = ON["schedule"][0]["cron"].split()
    assert rest == ["*", "*", "*"]
    assert int(hour) >= 6  # BrainyQuote's feed is stamped 05:00 GMT; run after it has changed
    assert "workflow_dispatch" in ON


def test_only_writes_contents_and_needs_no_secrets():
    assert DOC["permissions"] == {"contents": "write"}
    assert "secrets." not in TEXT and "${{" not in TEXT.replace("${{ github", "")


def test_wallpapers_and_quote_are_separate_steps_that_cannot_block_each_other():
    wallpapers = next(s for s in JOB["steps"] if s.get("run") == "python -m scripts.cli wallpapers")
    quote = next(s for s in JOB["steps"] if s.get("run") == "python -m scripts.cli quote")
    assert wallpapers["id"] == "wallpapers" and quote["id"] == "quote"
    assert wallpapers["continue-on-error"] is True and quote["continue-on-error"] is True
    steps = JOB["steps"]
    assert steps.index(wallpapers) < steps.index(quote) < steps.index(step("Commit to main"))


def test_a_failed_step_still_fails_the_run_after_the_commit():
    steps = JOB["steps"]
    last = steps[-1]
    assert last["name"] == "Fail the run if a step failed"
    assert "steps.wallpapers.outcome == 'failure'" in last["if"] and "steps.quote.outcome == 'failure'" in last["if"]
    assert "exit 1" in last["run"] and steps.index(last) > steps.index(step("Commit to main"))


def test_main_only_and_only_the_wallpaper_folder_and_quote_file_are_committed():
    assert JOB["if"] == "github.ref == 'refs/heads/main'"
    commit = step("Commit to main")["run"]
    paths = "site/assets/wallpapers site/assets/quote.json"
    assert f"git add -A -- {paths}" in commit
    assert f'git commit -m "update wallpapers and quote" -- {paths}' in commit  # at most 10 words
