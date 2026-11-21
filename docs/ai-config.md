# AI configuration

Article analysis (`scripts/analyze.py`) calls a model you configure.

1. Copy `config/ai.example.yaml` to `config/ai.yaml` (git-ignored).
2. Set `provider` (`openai_compatible` or `anthropic`), `base_url`, `model`.
3. Set `api_key_env` to the NAME of an environment variable, e.g. `AI_API_KEY`. Never write the key itself into any file; a value that is not a plain variable name (letters, digits, underscore) is rejected, and the error never echoes it.
4. Optional: `temperature` (number) and `max_tokens` (positive integer). They are not sent unless set, except that `anthropic` always sends `max_tokens` (default 8192, because that API requires it). Raise `max_tokens` if replies are reported as truncated.
5. Export the variable in your shell, then run:

```
python -m scripts.analyze path/to/article.md [--force]
```

Output goes to `<article>.analysis.json` next to the Markdown. An existing valid analysis is reused unless `--force` is given. A failed analysis writes no file. Error messages name the missing variable, never its value.

`base_url` examples: `https://api.openai.com/v1` (openai_compatible, `/chat/completions` is appended), `https://api.anthropic.com` (anthropic, `/v1/messages` is appended).

The prompt template is `scripts/prompts/analysis.md`; `{{ARTICLE}}` is replaced by the article text.

## Errors and retries

- HTTP 401 or 403 aborts at once (no retry, and `run` stops instead of trying the next article); the message names only the status.
- HTTP 429 and 5xx are retried up to 3 times with 1s, 2s, 4s backoff. Other HTTP errors fail with the status and a short (at most 200 characters) sanitized slice of the response body; headers, request and key are never shown.
- A reply cut off at the token limit (`finish_reason: length` / `stop_reason: max_tokens`) is reported as truncated and the call is retried once more, then the article fails.
- Invalid or off-schema replies are retried twice with the failure named in the prompt; nothing partial is written.
- Each analysis records `source_sha256`, the hash of the article text it came from. A cached analysis whose hash differs (or is missing) is stale and is re-run.
