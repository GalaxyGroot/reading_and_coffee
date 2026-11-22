import json
from pathlib import Path

import pytest

from scripts.issue import Series, match_series

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "series_cases.json").read_text(encoding="utf-8"))
CASES = FIXTURE["cases"]
SERIES = [Series(**s) for s in FIXTURE["series"]]


@pytest.mark.parametrize("case", CASES, ids=lambda c: repr(c["title"]))
def test_series_cases(case):
    assert match_series(case["title"], SERIES) == case["expected_slugs"]
