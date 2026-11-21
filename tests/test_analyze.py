import json

import pytest

from scripts.ai_config import AIConfig
from scripts.analyze import AnalysisFailed, analyze_article

GOOD = {
    "takeaways": ["a", "b", "c"],
    "key_points": ["k"],
    "background": ["bg"],
    "questions": ["q"],
    "mind_tree": {"label": "root", "children": [{"label": "c1", "children": []}]},
}
CFG = AIConfig("openai_compatible", "https://x.test/v1", "m", "k")


class FakeClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts = []

    def complete(self, prompt):
        self.prompts.append(prompt)
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


@pytest.fixture
def md(tmp_path):
    p = tmp_path / "2026-01-01" / "my-article.md"
    p.parent.mkdir()
    p.write_text("# Title\n\nUNIQUE_ARTICLE_TEXT", encoding="utf-8")
    return p


def out_path(md):
    return md.with_name("my-article.analysis.json")


def test_valid_response_writes_analysis_json(md):
    c = FakeClient(json.dumps(GOOD))
    result = analyze_article(md, CFG, c)
    assert result == GOOD
    assert json.loads(out_path(md).read_text(encoding="utf-8")) == GOOD
    p = c.prompts[0]
    assert "UNIQUE_ARTICLE_TEXT" in p and "English" in p and "JSON" in p
    assert "takeaways" in p and "mind_tree" in p


def test_fenced_json_is_extracted(md):
    c = FakeClient("Here you go:\n```json\n" + json.dumps(GOOD) + "\n```\n")
    assert analyze_article(md, CFG, c) == GOOD


def test_invalid_json_retried_then_flagged(md):
    c = FakeClient("not json at all")
    with pytest.raises(AnalysisFailed):
        analyze_article(md, CFG, c, retries=2)
    assert len(c.prompts) == 3
    assert not out_path(md).exists()


def test_schema_invalid_retried_then_succeeds(md):
    bad = dict(GOOD, takeaways=["only one"])
    c = FakeClient(json.dumps(bad), json.dumps(GOOD))
    assert analyze_article(md, CFG, c) == GOOD
    assert len(c.prompts) == 2
    assert "takeaways" in c.prompts[1]  # retry names the failure


def test_schema_invalid_never_leaves_file(md):
    c = FakeClient(json.dumps(dict(GOOD, takeaways=[])))
    with pytest.raises(AnalysisFailed):
        analyze_article(md, CFG, c, retries=1)
    assert not out_path(md).exists()
    assert not list(md.parent.glob("*.tmp"))


def test_cached_analysis_skips_client_call(md):
    out_path(md).write_text(json.dumps(GOOD), encoding="utf-8")
    c = FakeClient("should not be used")
    assert analyze_article(md, CFG, c) == GOOD
    assert c.prompts == []


def test_force_reanalyzes(md):
    out_path(md).write_text(json.dumps(GOOD), encoding="utf-8")
    new = dict(GOOD, takeaways=["x", "y", "z"])
    c = FakeClient(json.dumps(new))
    assert analyze_article(md, CFG, c, force=True) == new
    assert len(c.prompts) == 1
    assert json.loads(out_path(md).read_text(encoding="utf-8")) == new


def test_corrupt_cache_is_reanalyzed(md):
    out_path(md).write_text("{broken", encoding="utf-8")
    c = FakeClient(json.dumps(GOOD))
    assert analyze_article(md, CFG, c) == GOOD


def test_clients_use_expected_endpoints_and_parse(monkeypatch):
    import io
    from scripts import analyze as an

    seen = {}

    def fake_urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        body = ({"choices": [{"message": {"content": "OA"}}]} if "chat" in req.full_url
                else {"content": [{"type": "text", "text": "AN"}]})
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(an.urllib.request, "urlopen", fake_urlopen)
    assert an.OpenAICompatibleClient(CFG).complete("p") == "OA"
    assert seen["url"] == "https://x.test/v1/chat/completions"
    assert seen["headers"]["authorization"] == "Bearer k"
    acfg = AIConfig("anthropic", "https://a.test", "m", "k")
    assert an.make_client(acfg).complete("p") == "AN"
    assert seen["url"] == "https://a.test/v1/messages"


def test_http_error_message_has_no_key(monkeypatch):
    import urllib.error
    from scripts import analyze as an

    def boom(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)

    monkeypatch.setattr(an.urllib.request, "urlopen", boom)
    with pytest.raises(an.ModelClientError) as ei:
        an.OpenAICompatibleClient(AIConfig("openai_compatible", "https://x.test", "m", "sekrit")).complete("p")
    assert "sekrit" not in str(ei.value)
