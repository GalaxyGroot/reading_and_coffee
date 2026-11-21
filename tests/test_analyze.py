import hashlib
import io
import json
import urllib.error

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


def sha(md):
    return hashlib.sha256(md.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def hashed(md, data=GOOD):
    return dict(data, source_sha256=sha(md))


def out_path(md):
    return md.with_name("my-article.analysis.json")


def test_valid_response_writes_analysis_json(md):
    c = FakeClient(json.dumps(GOOD))
    result = analyze_article(md, CFG, c)
    assert result == hashed(md)
    assert json.loads(out_path(md).read_text(encoding="utf-8")) == hashed(md)
    p = c.prompts[0]
    assert "UNIQUE_ARTICLE_TEXT" in p and "English" in p and "JSON" in p
    assert "takeaways" in p and "mind_tree" in p


def test_fenced_json_is_extracted(md):
    c = FakeClient("Here you go:\n```json\n" + json.dumps(GOOD) + "\n```\n")
    assert analyze_article(md, CFG, c) == hashed(md)


def test_invalid_json_retried_then_flagged(md):
    c = FakeClient("not json at all")
    with pytest.raises(AnalysisFailed):
        analyze_article(md, CFG, c, retries=2)
    assert len(c.prompts) == 3
    assert not out_path(md).exists()


def test_schema_invalid_retried_then_succeeds(md):
    bad = dict(GOOD, takeaways=["only one"])
    c = FakeClient(json.dumps(bad), json.dumps(GOOD))
    assert analyze_article(md, CFG, c) == hashed(md)
    assert len(c.prompts) == 2
    assert "takeaways" in c.prompts[1]  # retry names the failure


def test_schema_invalid_never_leaves_file(md):
    c = FakeClient(json.dumps(dict(GOOD, takeaways=[])))
    with pytest.raises(AnalysisFailed):
        analyze_article(md, CFG, c, retries=1)
    assert not out_path(md).exists()
    assert not list(md.parent.glob("*.tmp"))


def test_cached_analysis_skips_client_call(md):
    out_path(md).write_text(json.dumps(hashed(md)), encoding="utf-8")
    c = FakeClient("should not be used")
    assert analyze_article(md, CFG, c) == hashed(md)
    assert c.prompts == []


def test_cache_with_different_source_hash_is_stale(md):
    out_path(md).write_text(json.dumps(dict(GOOD, source_sha256="0" * 64)), encoding="utf-8")
    new = dict(GOOD, takeaways=["x", "y", "z"])
    c = FakeClient(json.dumps(new))
    assert analyze_article(md, CFG, c) == hashed(md, new)
    assert len(c.prompts) == 1


def test_cache_without_source_hash_is_stale(md):
    out_path(md).write_text(json.dumps(GOOD), encoding="utf-8")
    c = FakeClient(json.dumps(GOOD))
    analyze_article(md, CFG, c)
    assert len(c.prompts) == 1


def test_edited_article_invalidates_cache(md):
    c = FakeClient(json.dumps(GOOD))
    analyze_article(md, CFG, c)
    md.write_text(md.read_text(encoding="utf-8") + " edited", encoding="utf-8")
    analyze_article(md, CFG, c)
    assert len(c.prompts) == 2


def test_force_reanalyzes(md):
    out_path(md).write_text(json.dumps(hashed(md)), encoding="utf-8")
    new = dict(GOOD, takeaways=["x", "y", "z"])
    c = FakeClient(json.dumps(new))
    assert analyze_article(md, CFG, c, force=True) == hashed(md, new)
    assert len(c.prompts) == 1
    assert json.loads(out_path(md).read_text(encoding="utf-8")) == hashed(md, new)


def test_corrupt_cache_is_reanalyzed(md):
    out_path(md).write_text("{broken", encoding="utf-8")
    c = FakeClient(json.dumps(GOOD))
    assert analyze_article(md, CFG, c) == hashed(md)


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


# --- model error handling (fake transport: urlopen is monkeypatched, sleep is injected) ---

KEY = "sk-very-secret"
KCFG = AIConfig("openai_compatible", "https://x.test/v1", "m", KEY)


def _http_error(code, body=b""):
    return urllib.error.HTTPError("https://x.test/v1", code, "x", {"Authorization": KEY},
                                  io.BytesIO(body))


class Transport:
    """Plays scripted outcomes: an exception to raise or a dict to return as the JSON body."""

    def __init__(self, *outcomes):
        self.outcomes, self.requests = list(outcomes), []

    def __call__(self, req, timeout=0):
        self.requests.append(json.loads(req.data.decode()))
        out = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(out, Exception):
            raise out
        return io.BytesIO(json.dumps(out).encode())


def _oa(content="ok", finish="stop"):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}]}


def _client(monkeypatch, *outcomes, cfg=KCFG):
    from scripts import analyze as an
    t = Transport(*outcomes)
    monkeypatch.setattr(an.urllib.request, "urlopen", t)
    sleeps = []
    return an.make_client(cfg, sleep=sleeps.append), t, sleeps


@pytest.mark.parametrize("code", [401, 403])
def test_auth_errors_abort_without_retry(monkeypatch, md, code):
    from scripts.analyze import AnalysisAborted
    client, t, sleeps = _client(monkeypatch, _http_error(code, b"secret detail " + KEY.encode()))
    with pytest.raises(AnalysisAborted) as ei:
        analyze_article(md, KCFG, client)
    assert len(t.requests) == 1 and sleeps == []
    msg = str(ei.value)
    assert str(code) in msg and KEY not in msg and "secret detail" not in msg


@pytest.mark.parametrize("code", [429, 500, 503])
def test_retryable_status_backs_off_then_succeeds(monkeypatch, code):
    client, t, sleeps = _client(monkeypatch, _http_error(code), _http_error(code), _oa("done"))
    assert client.complete("p") == "done"
    assert len(t.requests) == 3 and sleeps == [1, 2]


def test_retryable_status_gives_up_with_body_snippet_and_no_key(monkeypatch):
    from scripts.analyze import ModelClientError
    body = ("overloaded " + KEY + " " + "x" * 500).encode()
    client, t, sleeps = _client(monkeypatch, _http_error(503, body))
    with pytest.raises(ModelClientError) as ei:
        client.complete("p")
    assert len(t.requests) == 4 and sleeps == [1, 2, 4]
    msg = str(ei.value)
    assert "503" in msg and "overloaded" in msg and KEY not in msg
    assert len(msg) < 300


def test_other_http_error_includes_sanitized_snippet(monkeypatch):
    from scripts.analyze import ModelClientError
    client, t, sleeps = _client(monkeypatch, _http_error(400, b"bad\nrequest\x00 here"))
    with pytest.raises(ModelClientError) as ei:
        client.complete("p")
    assert "model endpoint: bad request here" in str(ei.value) and sleeps == []


def test_temperature_and_max_tokens_omitted_by_default(monkeypatch):
    client, t, _ = _client(monkeypatch, _oa())
    client.complete("p")
    assert "temperature" not in t.requests[0] and "max_tokens" not in t.requests[0]
    cfg = AIConfig("openai_compatible", "https://x.test/v1", "m", KEY, 0.3, 1234)
    client, t, _ = _client(monkeypatch, _oa(), cfg=cfg)
    client.complete("p")
    assert t.requests[0]["temperature"] == 0.3 and t.requests[0]["max_tokens"] == 1234


def test_anthropic_max_tokens_default_and_override(monkeypatch):
    ok = {"content": [{"type": "text", "text": "A"}], "stop_reason": "end_turn"}
    client, t, _ = _client(monkeypatch, ok, cfg=AIConfig("anthropic", "https://a.test", "m", KEY))
    assert client.complete("p") == "A"
    assert t.requests[0]["max_tokens"] == 8192 and "temperature" not in t.requests[0]
    cfg = AIConfig("anthropic", "https://a.test", "m", KEY, 0.0, 500)
    client, t, _ = _client(monkeypatch, ok, cfg=cfg)
    client.complete("p")
    assert t.requests[0]["max_tokens"] == 500 and t.requests[0]["temperature"] == 0.0


def test_truncation_reported_and_retried_once_more(monkeypatch, md):
    from scripts.analyze import AnalysisFailed
    client, t, _ = _client(monkeypatch, _oa("{", finish="length"))
    with pytest.raises(AnalysisFailed) as ei:
        analyze_article(md, KCFG, client, retries=5)
    assert "truncated" in str(ei.value) and len(t.requests) == 2
    assert not out_path(md).exists()


def test_anthropic_truncation_detected(monkeypatch):
    from scripts.analyze import ModelTruncated
    bad = {"content": [{"type": "text", "text": "{"}], "stop_reason": "max_tokens"}
    client, _, _ = _client(monkeypatch, bad, cfg=AIConfig("anthropic", "https://a.test", "m", KEY))
    with pytest.raises(ModelTruncated):
        client.complete("p")


def test_truncated_once_then_success(monkeypatch, md):
    client, t, _ = _client(monkeypatch, _oa("{", finish="length"), _oa(json.dumps(GOOD)))
    assert analyze_article(md, KCFG, client)["takeaways"] == GOOD["takeaways"]
    assert len(t.requests) == 2


def test_prompt_requires_argument_map_and_critical_questions():
    from scripts.analyze import build_prompt
    p = build_prompt("ART")
    for needle in ("claims", "supporting evidence", "hidden assumptions", "in your own words",
                   "what the author assumes", "summar", "English", "JSON"):
        assert needle in p, needle
