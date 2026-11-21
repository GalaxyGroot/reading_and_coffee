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


@pytest.mark.parametrize("field", ["key_points", "background", "questions"])
def test_empty_arrays_rejected(field):
    data = copy.deepcopy(VALID)
    data[field] = []
    with pytest.raises(AnalysisInvalid, match=field):
        validate_analysis(data)


@pytest.mark.parametrize("blank", [" ", "\t\n", "   "])
def test_whitespace_only_string_rejected(blank):
    data = copy.deepcopy(VALID)
    data["key_points"] = [blank]
    with pytest.raises(AnalysisInvalid, match=r"key_points\[0\]"):
        validate_analysis(data)
    data = copy.deepcopy(VALID)
    data["mind_tree"]["label"] = blank
    with pytest.raises(AnalysisInvalid, match="mind_tree"):
        validate_analysis(data)


def test_bare_root_mind_tree_rejected():
    data = copy.deepcopy(VALID)
    data["mind_tree"] = {"label": "Root", "children": []}
    with pytest.raises(AnalysisInvalid, match=r"mind_tree\.children"):
        validate_analysis(data)


@pytest.mark.parametrize("bad", [[], "text", None, 3])
def test_non_dict_input_rejected(bad):
    with pytest.raises(AnalysisInvalid):
        validate_analysis(bad)


def test_wrong_types_rejected():
    data = copy.deepcopy(VALID)
    data["takeaways"] = "not a list"
    with pytest.raises(AnalysisInvalid, match="takeaways"):
        validate_analysis(data)
    data = copy.deepcopy(VALID)
    data["key_points"] = [1]
    with pytest.raises(AnalysisInvalid, match=r"key_points\[0\]"):
        validate_analysis(data)


def test_node_missing_label_rejected():
    data = copy.deepcopy(VALID)
    del data["mind_tree"]["children"][0]["label"]
    with pytest.raises(AnalysisInvalid, match="label"):
        validate_analysis(data)


def test_source_sha256_is_optional_string():
    data = copy.deepcopy(VALID)
    data["source_sha256"] = "ab" * 32
    validate_analysis(data)
    data["source_sha256"] = 5
    with pytest.raises(AnalysisInvalid, match="source_sha256"):
        validate_analysis(data)
