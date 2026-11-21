"""Analyze an article Markdown file with a configurable AI model."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from scripts.ai_config import AIConfig, load_ai_config
from scripts.analysis_schema import AnalysisInvalid, validate_analysis

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "analysis.md"
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class AnalysisFailed(Exception):
    """Analysis could not be produced after all retries; no file is written."""


class ModelClientError(Exception):
    """Transport or response-shape failure. Never contains the API key."""


class ModelClient(Protocol):
    def complete(self, prompt: str) -> str: ...


def _post_json(url: str, headers: dict, body: dict, timeout: int = 180) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ModelClientError(f"HTTP {e.code} from model endpoint") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ModelClientError(f"cannot reach model endpoint ({type(e).__name__})") from None
    except ValueError:
        raise ModelClientError("model endpoint returned non-JSON body") from None


class OpenAICompatibleClient:
    def __init__(self, cfg: AIConfig):
        self._cfg = cfg

    def complete(self, prompt: str) -> str:
        c = self._cfg
        data = _post_json(
            c.base_url.rstrip("/") + "/chat/completions",
            {"Authorization": f"Bearer {c.api_key}"},
            {"model": c.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2},
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ModelClientError("unexpected response shape from model endpoint") from None


class AnthropicClient:
    def __init__(self, cfg: AIConfig):
        self._cfg = cfg

    def complete(self, prompt: str) -> str:
        c = self._cfg
        data = _post_json(
            c.base_url.rstrip("/") + "/v1/messages",
            {"x-api-key": c.api_key, "anthropic-version": "2023-06-01"},
            {"model": c.model, "max_tokens": 4096, "messages": [{"role": "user", "content": prompt}]},
        )
        try:
            return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (KeyError, TypeError, AttributeError):
            raise ModelClientError("unexpected response shape from model endpoint") from None


def make_client(cfg: AIConfig) -> ModelClient:
    return AnthropicClient(cfg) if cfg.provider == "anthropic" else OpenAICompatibleClient(cfg)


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


def _load_cached(out: Path):
    try:
        data = json.loads(out.read_text(encoding="utf-8"))
        validate_analysis(data)
        return data
    except (OSError, ValueError):  # includes JSONDecodeError and AnalysisInvalid
        return None


def analyze_article(md_path: Path, cfg: AIConfig, client: ModelClient,
                    retries: int = 2, force: bool = False) -> dict:
    md_path = Path(md_path)
    out = analysis_path(md_path)
    if not force and out.is_file():
        cached = _load_cached(out)
        if cached is not None:
            return cached
    base_prompt = build_prompt(md_path.read_text(encoding="utf-8"))
    prompt, last = base_prompt, "no attempt made"
    for _ in range(retries + 1):
        try:
            data = extract_json(client.complete(prompt))
            validate_analysis(data)
        except (AnalysisInvalid, ModelClientError) as e:
            last = str(e)
            prompt = (base_prompt + f"\n\nYour previous reply was rejected: {last}. "
                      "Return corrected JSON only, following the field rules exactly.")
            continue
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
    ap.add_argument("--config", type=Path, default=Path("config/ai.yaml"))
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
