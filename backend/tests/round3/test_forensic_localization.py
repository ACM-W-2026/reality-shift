import pytest

from app.evaluators.forensic_localization import evaluate_regions


def mask():
    return [[(40, 42)] if 70 <= y < 72 else [] for y in range(100)]


def test_precise_selection_scores_and_overbroad_selection_fails():
    assert evaluate_regions([(0.4, 0.7, 0.42, 0.72)], mask(), 100, 100).passed
    assert not evaluate_regions([(0, 0, 1, 1)], mask(), 100, 100).passed
    assert not evaluate_regions([(0.1, 0.1, 0.12, 0.12)], mask(), 100, 100).passed


def test_overlaps_count_once():
    result = evaluate_regions([(0.4, 0.7, 0.42, 0.72)] * 2, mask(), 100, 100)
    assert (result.hit_pixels, result.selected_pixels, result.mask_pixels) == (4, 4, 4)


@pytest.mark.parametrize("rect", [[0, 0, 2, 1], [0, 0, float("nan"), 1], [0, 0, 0, 1]])
def test_invalid_coordinates_rejected(rect):
    with pytest.raises(ValueError):
        evaluate_regions([rect], mask(), 100, 100)
