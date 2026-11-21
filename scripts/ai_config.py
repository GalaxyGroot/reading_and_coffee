"""Load AI provider settings. The API key comes only from an environment variable."""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PROVIDERS = ("openai_compatible", "anthropic")


class ConfigError(Exception):
    """Bad or incomplete AI config. Messages name the env var, never its value."""


@dataclass(frozen=True)
class AIConfig:
    provider: str
    base_url: str
    model: str
    api_key: str = field(repr=False)
    temperature: float | None = None  # omitted from requests when None
    max_tokens: int | None = None  # omitted when None (anthropic then uses 8192)


def load_ai_config(path: Path) -> AIConfig:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"AI config not found: {path} (copy config/ai.example.yaml to config/ai.yaml)")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path}: invalid YAML ({type(e).__name__})") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping of settings")
    for name in ("provider", "base_url", "model", "api_key_env"):
        if not isinstance(data.get(name), str) or not data[name].strip():
            raise ConfigError(f"{path}: missing or empty field: {name}")
    if data["provider"] not in PROVIDERS:
        raise ConfigError(f"{path}: provider must be one of {', '.join(PROVIDERS)}")
    env_name = data["api_key_env"].strip()
    if not _ENV_NAME.fullmatch(env_name) or env_name.startswith("sk-"):
        raise ConfigError(f"{path}: api_key_env must be the NAME of an environment variable "
                          "(letters, digits, underscore), not the key itself")
    key = os.environ.get(env_name)
    if not key:
        raise ConfigError(f"environment variable {env_name} is not set (it must hold the API key)")
    temperature, max_tokens = data.get("temperature"), data.get("max_tokens")
    if temperature is not None and (isinstance(temperature, bool)
                                    or not isinstance(temperature, (int, float))):
        raise ConfigError(f"{path}: temperature must be a number")
    if max_tokens is not None and (isinstance(max_tokens, bool) or not isinstance(max_tokens, int)
                                   or max_tokens < 1):
        raise ConfigError(f"{path}: max_tokens must be a positive integer")
    return AIConfig(data["provider"], data["base_url"].strip(), data["model"].strip(), key,
                    temperature, max_tokens)
