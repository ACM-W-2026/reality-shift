import pytest

from app.evaluators.deep_dive_rules import depth_label, match_answer, round_score


@pytest.mark.parametrize(
    ("depth", "score"),
    [(0, 0), (1, 0), (2, 1), (10, 5), (20, 9), (39, 18), (40, 18), (60, 18)],
)
def test_score_conversion(depth, score):
    assert round_score(depth) == score


@pytest.mark.parametrize(
    ("depth", "label"),
    [
        (0, "Surface"),
        (7, "Surface"),
        (8, "Reef"),
        (19, "Reef"),
        (20, "Trench"),
        (35, "Trench"),
        (36, "Abyss"),
    ],
)
def test_depth_boundaries(depth, label):
    assert depth_label(depth) == label


def test_matching_normalization_aliases_and_spelling():
    answers = {"Synthetic Sentinel": ["The Watcher"], "Another Character": []}
    assert match_answer("THE WATCHER!", answers) == "Synthetic Sentinel"
    assert match_answer("synthetic sentinal", answers) == "Synthetic Sentinel"
    assert match_answer("unlisted response", answers) is None


def test_ambiguous_aliases_are_not_silently_credited():
    assert match_answer("Alias", {"First": ["alias"], "Second": ["alias"]}) is None


def test_apostrophes_and_hyphens_are_optional():
    answers = {"Captain's Test-Case": []}
    assert match_answer("captains test case", answers) == "Captain's Test-Case"
    assert match_answer("captains testcase", answers) == "Captain's Test-Case"


@pytest.mark.parametrize("value", [-1, 1.5, True])
def test_invalid_depth(value):
    with pytest.raises(ValueError):
        round_score(value)
    with pytest.raises(ValueError):
        depth_label(value)
