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


def test_optional_temperature_and_max_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_TEST_KEY", "sk-secret")
    cfg = load_ai_config(_write(tmp_path))
    assert cfg.temperature is None and cfg.max_tokens is None
    p = _write(tmp_path)
    p.write_text(p.read_text(encoding="utf-8") + "temperature: 0.2\nmax_tokens: 4000\n", encoding="utf-8")
    cfg = load_ai_config(p)
    assert cfg.temperature == 0.2 and cfg.max_tokens == 4000


@pytest.mark.parametrize("extra", ["temperature: hot\n", "max_tokens: 0\n", "max_tokens: 1.5\n",
                                   "max_tokens: true\n"])
def test_bad_temperature_or_max_tokens_rejected(tmp_path, monkeypatch, extra):
    monkeypatch.setenv("MY_TEST_KEY", "sk-secret")
    p = _write(tmp_path)
    p.write_text(p.read_text(encoding="utf-8") + extra, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_ai_config(p)


FAKE_KEY = "sk-ant-FAKE-not-a-real-key-123"


@pytest.mark.parametrize("bad", [FAKE_KEY, "sk-abc", "has space", "1STARTS_WITH_DIGIT", "A-B", "a.b"])
def test_key_shaped_api_key_env_rejected_without_echo(tmp_path, monkeypatch, bad):
    monkeypatch.setenv(bad, "x")  # even if such a variable existed
    p = _write(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("MY_TEST_KEY", f"'{bad}'"), encoding="utf-8")
    with pytest.raises(ConfigError) as ei:
        load_ai_config(p)
    assert bad not in str(ei.value) and "NAME of an environment variable" in str(ei.value)


def test_cli_never_prints_a_key_pasted_into_api_key_env(tmp_path, synthetic_pdf, capsys):
    from scripts.cli import main
    p = _write(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("MY_TEST_KEY", FAKE_KEY), encoding="utf-8")
    rc = main(["run", str(synthetic_pdf), "--issue-date", "2026-11-01", "--config", str(p),
               "--vault", str(tmp_path / "v"), "--work-dir", str(tmp_path / "w")])
    cap = capsys.readouterr()
    assert rc == 1 and "NAME of an environment variable" in cap.err
    assert FAKE_KEY not in cap.out + cap.err
