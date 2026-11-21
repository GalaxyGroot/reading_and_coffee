import json
from pathlib import Path

import pytest

from scripts.issue import load_series, match_series

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "tests" / "fixtures" / "series_cases.json").read_text(encoding="utf-8"))
SERIES = load_series(ROOT / "config" / "series.yaml")


@pytest.mark.parametrize("case", CASES, ids=lambda c: repr(c["title"]))
def test_series_cases(case):
    assert match_series(case["title"], SERIES) == case["expected_slugs"]
