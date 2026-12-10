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
    assert (result.hit_pixels, result.selected_pixels, result.mask_pixels) == (4, 9, 4)


def test_normalized_one_includes_last_pixel():
    edge_mask = [[] for _ in range(1882)]
    edge_mask[-1] = [(1095, 1096)]
    result = evaluate_regions([(0.9999, 0.9999, 1, 1)], edge_mask, 1096, 1882)
    assert (result.hit_pixels, result.selected_pixels, result.mask_pixels) == (1, 1, 1)
    assert result.passed


@pytest.mark.parametrize("rect", [[0, 0, 2, 1], [0, 0, float("nan"), 1], [0, 0, 0, 1]])
def test_invalid_coordinates_rejected(rect):
    with pytest.raises(ValueError):
        evaluate_regions([rect], mask(), 100, 100)


def test_intermediate_assets_are_gated_and_set_scoped(
    client, login, provision, command_body
):
    from operations.test_operations import apply, ok

    from app.evaluators.image_forensics import ImageForensics
    from app.services.content import EvidenceSpec

    admin = login(provision(role="organiser")[1], "organiser")
    pack = client.app.app.app.app.state.pack
    pack.evaluators["image-forensics"] = ImageForensics()
    asset_ids = ("test-calibration", "test-comparison")
    for set_id in ("A", "B"):
        content = pack.sets[set_id]
        content.public["image-forensics"] = {
            "instructions": "Synthetic lab",
            "calibration_samples": [],
            "calibration_canvas": {},
            "images": [],
            "canvas": {},
        }
        content.private["image-forensics"] = {
            "calibration_answer_key": {},
            "provenance": {"round2_current_game_hash_fragment": "fake"},
        }
        for gate, asset_id in zip(
            ("lab-controls", "lab-views"), asset_ids, strict=True
        ):
            assigned_id = f"{asset_id}-{set_id.lower()}"
            content.manifest.assets[assigned_id] = content.manifest.assets[
                "synthetic-briefing"
            ]
            content.manifest.evidence[gate] = EvidenceSpec(
                title=gate, summary="Synthetic", asset_ids=[assigned_id]
            )
    team_id, credentials = provision("A")
    team = login(credentials)
    apply(
        client,
        admin,
        command_body,
        "unlock_round",
        team_id,
        round_id="r2",
        choice="original",
    )
    apply(
        client,
        admin,
        command_body,
        "unlock_round",
        team_id,
        round_id="r3",
        choice="isolate",
    )
    route = "/api/v1/puzzles"
    state = ok(client.get("/api/v1/state", headers=team))
    state = ok(
        client.post(
            f"{route}/deep-dive/start",
            headers=team,
            json=command_body(state["revision"]),
        )
    )
    state = ok(
        client.post(
            f"{route}/deep-dive/assistance",
            headers=team,
            json=command_body(state["revision"]),
        )
    )["state"]

    def asset(asset_id):
        return client.get(f"/api/v1/evidence/assets/{asset_id}/grant", headers=team)

    assert asset("test-calibration-a").status_code == 404
    state = ok(
        client.post(
            f"{route}/image-forensics/start",
            headers=team,
            json=command_body(state["revision"]),
        )
    )
    grant = ok(asset("test-calibration-a"))
    assert client.get(grant["url"], headers=team).status_code == 200
    assert asset("test-calibration-b").status_code == 404
    assert asset("test-comparison-a").status_code == 404
    result = ok(
        client.post(
            f"{route}/image-forensics/submissions",
            headers=team,
            json=command_body(
                state["revision"],
                step_id="calibration",
                answer={"matches": {}, "credential": "wrong"},
            ),
        )
    )
    assert result["state"]["question"]["step_id"] == "compare-localize"
    assert asset("test-comparison-a").status_code == 200
