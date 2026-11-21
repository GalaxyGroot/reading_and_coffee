# AI configuration

Article analysis (`scripts/analyze.py`) calls a model you configure.

1. Copy `config/ai.example.yaml` to `config/ai.yaml` (git-ignored).
2. Set `provider` (`openai_compatible` or `anthropic`), `base_url`, `model`.
3. Set `api_key_env` to the NAME of an environment variable, e.g. `AI_API_KEY`. Never write the key itself into any file.
4. Export the variable in your shell, then run:

```
python -m scripts.analyze path/to/article.md [--force]
```

Output goes to `<article>.analysis.json` next to the Markdown. An existing valid analysis is reused unless `--force` is given. A failed analysis writes no file. Error messages name the missing variable, never its value.

`base_url` examples: `https://api.openai.com/v1` (openai_compatible, `/chat/completions` is appended), `https://api.anthropic.com` (anthropic, `/v1/messages` is appended).

The prompt template is `scripts/prompts/analysis.md`; `{{ARTICLE}}` is replaced by the article text.
