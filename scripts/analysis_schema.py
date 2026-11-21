"""Validate article analysis JSON against spec/analysis.schema.json."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "spec" / "analysis.schema.json"
_VALIDATOR = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


class AnalysisInvalid(ValueError):
    """Analysis JSON failed validation; message names the failing field path."""


def _path(error) -> str:
    out = ""
    for part in error.absolute_path:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "(root)"


def validate_analysis(data: dict) -> None:
    errors = sorted(_VALIDATOR.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    if errors:
        e = errors[0]
        if e.validator == "required":
            missing = e.message.split("'")[1]
            where = _path(e)
            field = missing if where == "(root)" else f"{where}.{missing}"
            raise AnalysisInvalid(f"{field}: required field is missing")
        raise AnalysisInvalid(f"{_path(e)}: {e.message}")
