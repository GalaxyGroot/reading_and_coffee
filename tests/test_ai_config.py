import pytest

from scripts.ai_config import ConfigError, load_ai_config


def _write(tmp_path, provider="openai_compatible"):
    p = tmp_path / "ai.yaml"
    p.write_text(
        f"provider: {provider}\nbase_url: https://x.test/v1\nmodel: m1\napi_key_env: MY_TEST_KEY\n",
        encoding="utf-8",
    )
    return p


def test_loads_config_with_key_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", "sk-secret")
    cfg = load_ai_config(_write(tmp_path))
    assert (cfg.provider, cfg.base_url, cfg.model, cfg.api_key) == (
        "openai_compatible", "https://x.test/v1", "m1", "sk-secret")


def test_missing_env_var_names_variable_not_value(tmp_path, monkeypatch):
    monkeypatch.delenv("MY_TEST_KEY", raising=False)
    with pytest.raises(ConfigError) as ei:
        load_ai_config(_write(tmp_path))
    assert "MY_TEST_KEY" in str(ei.value)


def test_repr_does_not_leak_key(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", "sk-secret")
    assert "sk-secret" not in repr(load_ai_config(_write(tmp_path)))


def test_bad_provider_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", "k")
    with pytest.raises(ConfigError, match="provider"):
        load_ai_config(_write(tmp_path, provider="nope"))


def test_missing_file_and_missing_field(tmp_path):
    with pytest.raises(ConfigError):
        load_ai_config(tmp_path / "absent.yaml")
    p = tmp_path / "ai.yaml"
    p.write_text("provider: anthropic\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="base_url"):
        load_ai_config(p)
