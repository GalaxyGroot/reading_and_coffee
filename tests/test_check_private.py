from scripts.check_private import check, forbidden_paths, secret_lines

DIFF = """diff --git a/x.py b/x.py
+++ b/x.py
@@ -0,0 +1,3 @@
+ok = 1
+KEY = "{key}"
+other = 2
"""


def test_forbidden_paths_flagged():
    paths = ["config/ai.yaml", "input/TE_2026-11-14.pdf", "a/b.pdf", ".env", "work/x.md", "docs/ok.md"]
    assert forbidden_paths(paths) == paths[:-1]


def test_example_config_and_docs_allowed():
    assert forbidden_paths(["config/ai.example.yaml", "docs/ai-config.md", "scripts/cli.py"]) == []


def test_anthropic_style_key_flagged_without_printing_value():
    key = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3"
    hits = secret_lines(DIFF.format(key=key))
    assert hits == [("x.py", 2)]
    assert all(key not in str(h) for h in hits)


def test_fake_fixture_not_flagged():
    assert secret_lines(DIFF.format(key="sk-ant-FAKE-not-a-real-key-123456789")) == []


def test_clean_change_passes():
    assert check(["scripts/cli.py"], DIFF.format(key="hello")) == []
