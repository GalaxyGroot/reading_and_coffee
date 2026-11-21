"""Analyze an article Markdown file with a configurable AI model."""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from scripts.ai_config import AIConfig, load_ai_config
from scripts.analysis_schema import AnalysisInvalid, validate_analysis

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "analysis.md"
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "ai.yaml"
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class AnalysisFailed(Exception):
    """Analysis could not be produced after all retries; no file is written."""


class AnalysisAborted(AnalysisFailed):
    """Retrying (or continuing with other articles) is pointless, e.g. bad credentials."""


class ModelClientError(Exception):
    """Transport or response-shape failure. Never contains the API key."""


class ModelAuthError(ModelClientError):
    """HTTP 401/403: the credentials or permissions are wrong; never retried."""


class ModelTruncated(ModelClientError):
    """The model stopped at its token limit, so the reply is incomplete."""


class ModelClient(Protocol):
    def complete(self, prompt: str) -> str: ...


RETRY_STATUSES = (429, 500, 502, 503, 504)
HTTP_RETRIES = 3  # extra attempts after the first, with 1s, 2s, 4s backoff
DEFAULT_ANTHROPIC_MAX_TOKENS = 8192  # the Anthropic API requires max_tokens


def _error_snippet(e: urllib.error.HTTPError, secrets: tuple = ()) -> str:
    """Short single-line slice of the error body; never headers, request or key."""
    try:
        raw = e.read(1000)
    except Exception:  # noqa: BLE001 - the body is optional diagnostics
        return ""
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    return " ".join(text.split())[:200]


def _post_json(url: str, headers: dict, body: dict, timeout: int = 180,
               sleep=time.sleep, secrets: tuple = ()) -> dict:
    payload = json.dumps(body).encode("utf-8")
    for attempt in range(HTTP_RETRIES + 1):
        req = urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json", **headers}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise ModelAuthError(
                    f"HTTP {e.code} from model endpoint: check the API key and its permissions"
                ) from None
            if e.code in RETRY_STATUSES and attempt < HTTP_RETRIES:
                sleep(2 ** attempt)
                continue
            snippet = _error_snippet(e, secrets)
            raise ModelClientError(
                f"HTTP {e.code} from model endpoint" + (f": {snippet}" if snippet else "")
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ModelClientError(f"cannot reach model endpoint ({type(e).__name__})") from None
        except ValueError:
            raise ModelClientError("model endpoint returned non-JSON body") from None
    raise ModelClientError("model endpoint kept failing")  # pragma: no cover


class OpenAICompatibleClient:
    def __init__(self, cfg: AIConfig, sleep=time.sleep):
        self._cfg = cfg
        self._sleep = sleep

    def complete(self, prompt: str) -> str:
        c = self._cfg
        body = {"model": c.model, "messages": [{"role": "user", "content": prompt}]}
        if c.temperature is not None:
            body["temperature"] = c.temperature
        if c.max_tokens is not None:
            body["max_tokens"] = c.max_tokens
        data = _post_json(c.base_url.rstrip("/") + "/chat/completions",
                          {"Authorization": f"Bearer {c.api_key}"}, body,
                          sleep=self._sleep, secrets=(c.api_key,))
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"]
            finish = choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ModelClientError("unexpected response shape from model endpoint") from None
        if finish == "length":
            raise ModelTruncated("reply truncated (finish_reason=length); raise max_tokens")
        return text


class AnthropicClient:
    def __init__(self, cfg: AIConfig, sleep=time.sleep):
        self._cfg = cfg
        self._sleep = sleep

    def complete(self, prompt: str) -> str:
        c = self._cfg
        body = {"model": c.model, "max_tokens": c.max_tokens or DEFAULT_ANTHROPIC_MAX_TOKENS,
                "messages": [{"role": "user", "content": prompt}]}
        if c.temperature is not None:
            body["temperature"] = c.temperature
        data = _post_json(c.base_url.rstrip("/") + "/v1/messages",
                          {"x-api-key": c.api_key, "anthropic-version": "2023-06-01"}, body,
                          sleep=self._sleep, secrets=(c.api_key,))
        try:
            text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
            stop = data.get("stop_reason")
        except (KeyError, TypeError, AttributeError):
            raise ModelClientError("unexpected response shape from model endpoint") from None
        if stop == "max_tokens":
            raise ModelTruncated("reply truncated (stop_reason=max_tokens); raise max_tokens")
        return text


def make_client(cfg: AIConfig, sleep=time.sleep) -> ModelClient:
    cls = AnthropicClient if cfg.provider == "anthropic" else OpenAICompatibleClient
    return cls(cfg, sleep=sleep)


def build_prompt(article_text: str) -> str:
    template = PROMPT_PATH.read_text(encoding="utf-8")
    return template.replace("{{ARTICLE}}", article_text)


def extract_json(text: str) -> dict:
    """Parse the model reply, stripping a Markdown code fence if present."""
    candidate = text.strip()
    m = _FENCE.search(candidate)
    if m:
        candidate = m.group(1).strip()
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            raise AnalysisInvalid("reply is not valid JSON") from None
        try:
            data = json.loads(candidate[start:end + 1])
        except json.JSONDecodeError:
            raise AnalysisInvalid("reply is not valid JSON") from None
    if not isinstance(data, dict):
        raise AnalysisInvalid("reply JSON is not an object")
    return data


def analysis_path(md_path: Path) -> Path:
    """Analysis file sits next to the Markdown; derived from the path, never from the article id."""
    md_path = Path(md_path)
    return md_path.with_name(md_path.stem + ".analysis.json")


def _load_cached(out: Path, sha: str):
    """A cached analysis counts only if valid and made from this exact article text."""
    try:
        data = json.loads(out.read_text(encoding="utf-8"))
        validate_analysis(data)
    except (OSError, ValueError):  # includes JSONDecodeError and AnalysisInvalid
        return None
    return data if data.get("source_sha256") == sha else None


def analyze_article(md_path: Path, cfg: AIConfig, client: ModelClient,
                    retries: int = 2, force: bool = False) -> dict:
    md_path = Path(md_path)
    out = analysis_path(md_path)
    article = md_path.read_text(encoding="utf-8")
    sha = hashlib.sha256(article.encode("utf-8")).hexdigest()
    if not force and out.is_file():
        cached = _load_cached(out, sha)
        if cached is not None:
            return cached
    base_prompt = build_prompt(article)
    prompt, last, truncated = base_prompt, "no attempt made", 0
    for _ in range(retries + 1):
        try:
            data = extract_json(client.complete(prompt))
            validate_analysis(data)
        except ModelAuthError as e:
            raise AnalysisAborted(f"{md_path.name}: {e}") from None
        except (AnalysisInvalid, ModelClientError) as e:
            last = str(e)
            if isinstance(e, ModelTruncated):
                truncated += 1
                if truncated >= 2:  # the same call will not fit; stop spending tokens
                    raise AnalysisFailed(f"{md_path.name}: {last} (truncated twice)") from None
            prompt = (base_prompt + f"\n\nYour previous reply was rejected: {last}. "
                      "Return corrected JSON only, following the field rules exactly.")
            continue
        data = {**data, "source_sha256": sha}
        tmp = out.with_name(out.name + ".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)
        return data
    raise AnalysisFailed(f"{md_path.name}: analysis failed after {retries + 1} attempts: {last}")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Analyze one article Markdown file.")
    ap.add_argument("md", type=Path)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_ai_config(args.config)
    analyze_article(args.md, cfg, make_client(cfg), force=args.force)
    print(f"wrote {analysis_path(args.md)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # ConfigError / AnalysisFailed: message only, no traceback
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
