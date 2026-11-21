import copy

import pytest

from scripts.analysis_schema import AnalysisInvalid, validate_analysis

VALID = {
    "takeaways": ["First takeaway.", "Second takeaway.", "Third takeaway."],
    "key_points": ["A key point."],
    "background": ["Some background."],
    "mind_tree": {
        "label": "Root",
        "children": [
            {"label": "Branch", "children": [{"label": "Leaf", "children": []}]},
        ],
    },
    "questions": ["What happens next?"],
}


def _chain(depth):
    node = {"label": f"n{depth}", "children": []}
    for i in range(depth - 1, 0, -1):
        node = {"label": f"n{i}", "children": [node]}
    return node


def test_valid_sample_passes():
    validate_analysis(copy.deepcopy(VALID))


def test_missing_field_rejected():
    data = copy.deepcopy(VALID)
    del data["background"]
    with pytest.raises(AnalysisInvalid, match="background"):
        validate_analysis(data)


def test_empty_string_rejected():
    data = copy.deepcopy(VALID)
    data["key_points"] = ["ok", ""]
    with pytest.raises(AnalysisInvalid, match=r"key_points\[1\]"):
        validate_analysis(data)


def test_mind_tree_too_deep_rejected():
    data = copy.deepcopy(VALID)
    data["mind_tree"] = _chain(4)
    validate_analysis(data)  # depth 4 is allowed
    data["mind_tree"] = _chain(5)
    with pytest.raises(AnalysisInvalid, match="mind_tree"):
        validate_analysis(data)


@pytest.mark.parametrize("n", [2, 6])
def test_takeaways_out_of_range_rejected(n):
    data = copy.deepcopy(VALID)
    data["takeaways"] = [f"t{i}" for i in range(n)]
    with pytest.raises(AnalysisInvalid, match="takeaways"):
        validate_analysis(data)
