"""Assigned-set Image Forensics gameplay."""

from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.engine.evaluator import Evaluation, Projection, Step
from app.evaluators import digital_evidence
from app.evaluators.forensic_localization import decode_mask, evaluate_regions
from app.schemas.game import Input

Analysis = Literal["ela", "noise_residual", "fft"]
Text = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
Coordinate = Annotated[float, Field(ge=0, le=1)]
STAGES = (
    "calibration",
    "compare-localize",
    "provenance-classification",
    "restore-panel",
)


CALIBRATION_READINGS = {
    "ela": "false_positives",
    "noise_residual": "local_corroboration",
    "fft": "supporting_context",
}


class Calibration(Input):
    matches: dict[Text, Literal["clean", "locally_manipulated", "clean_reencoded"]] = (
        Field(max_length=3)
    )
    credential: Text = ""
    interpretations: dict[Analysis, Text] = Field(default_factory=dict, max_length=3)


class Comparison(Input):
    image_id: Text
    regions: list[tuple[Coordinate, Coordinate, Coordinate, Coordinate]] = Field(
        max_length=128
    )
    readings: set[Analysis]


class Provenance(Input):
    classifications: dict[Text, Text] = Field(max_length=3)
    file_id: Text
    account_id: Text
    current_hash: Text
    modified_utc: Text


class Restore(Input):
    restore: Literal[True]


class ImageForensics:
    fixed_steps = True

    def __init__(self):
        self.masks = {}
        self.handoffs = {}

    def validate_content(self, public, private):
        if "digital_evidence" in public:
            digital_evidence.validate(public["digital_evidence"], private)
        if tuple(public["stage_order"]) != STAGES:
            raise ValueError("Unexpected forensic stage order")
        if public["asset_evidence_ids"] != {
            "calibration": "lab-controls",
            "comparison": "lab-views",
            "origin": "breach-origin",
        }:
            raise ValueError("Unexpected forensic asset gates")

    def prepare_content(self, content):
        from app.services.content import contained_file

        public = content.public["image-forensics"]
        private = content.private["image-forensics"]
        set_id = content.manifest.set_id
        self.handoffs[set_id] = content.manifest.puzzles[
            "image-forensics"
        ].recovery_state
        if "digital_evidence" in public:
            if (
                private["digital_evidence"]["origin"]
                != self.handoffs[set_id]["origin_node_id"]
            ):
                raise ValueError("Digital evidence origin does not match the handoff")
            return
        for gate, records in (
            ("lab-controls", public["calibration_samples"]),
            ("lab-views", public["images"]),
        ):
            asset_ids = {
                asset
                for item in records
                for asset in [
                    item["asset_id"],
                    *(view["asset_id"] for view in item["analysis_views"]),
                ]
            }
            if asset_ids != set(content.manifest.evidence[gate].asset_ids):
                raise ValueError("Forensics asset gate does not match the assigned set")
        if content.manifest.evidence["breach-origin"].asset_ids != [
            private["origin_marker_asset_id"]
        ]:
            raise ValueError("Forensics origin gate does not match the assigned set")
        provenance = private["provenance"]
        image = next(
            item
            for item in public["images"]
            if item["image_id"] == private["manipulated_image_id"]
        )
        if (
            provenance["investigation_set"] != set_id
            or provenance["round3_image_asset_id"] != image["asset_id"]
            or provenance["round3_image_binary_sha256"]
            != content.manifest.assets[image["asset_id"]].sha256
        ):
            raise ValueError("Forensics provenance does not match the image manifest")
        path = contained_file(content.root, private["localisation_mask_path"])
        if path.stat().st_size > 4_000_000:
            raise ValueError("Private mask exceeds size budget")
        data = path.read_bytes()
        if sha256(data).hexdigest() != private["localisation_mask_sha256"]:
            raise ValueError("Private mask checksum mismatch")
        canvas = public["canvas"]
        width, height = canvas["width"], canvas["height"]
        if (width, height) != (1096, 1882):
            raise ValueError("Unexpected forensic canvas size")
        self.masks[set_id] = decode_mask(
            data,
            width,
            height,
            private["localization_tolerance"]["mask_alpha_threshold"],
        )

    def stage_evidence(self, step_id):
        return {
            "calibration": ("lab-controls",),
            "compare-localize": ("lab-views",),
        }.get(step_id, ())

    def start(self, context):
        if "digital_evidence" in context.public:
            return Step(
                digital_evidence.STEPS[0],
                duration_seconds=digital_evidence.DURATION_SECONDS,
            )
        return Step(STAGES[0])

    def project(self, context, step_id):
        if step_id in digital_evidence.STEPS:
            return digital_evidence.project(context, step_id)
        public = context.public
        payload = {
            "presentation": "quarantine" if "isolate" in context.history else "unified",
            "previous": context.step_state.get("previous"),
        }
        if step_id == STAGES[0]:
            payload.update(
                samples=public["calibration_samples"],
                canvas=public["calibration_canvas"],
            )
        elif step_id == STAGES[1]:
            payload.update(images=public["images"], canvas=public["canvas"])
        elif step_id == STAGES[2]:
            payload.update(
                image_ids=[item["image_id"] for item in public["images"]],
                archive={
                    key: value
                    for key, value in context.prior_states.get(
                        "metadata-trail", {}
                    ).items()
                    if key in {"file_id", "account_id", "current_hash", "modified_utc"}
                },
            )
        return Projection(public["instructions"], payload)

    def answer_model(self, step_id):
        if step_id in digital_evidence.ANSWERS:
            return digital_evidence.ANSWERS[step_id]
        return dict(
            zip(STAGES, (Calibration, Comparison, Provenance, Restore), strict=True)
        )[step_id]

    def recover_state(self, context, fallback, *, timed_out):
        return {**fallback, **self.handoff(context, fallback)}

    def handoff(self, context, fallback):
        provenance = context.private["provenance"]
        return {
            "origin_node_id": fallback["origin_node_id"],
            "record_ids": fallback["record_ids"],
            "provenance": provenance,
            "report": context.step_state.get("report", {}),
        }

    def evaluate(self, context, step_id, answer):
        if step_id in digital_evidence.STEPS:
            return digital_evidence.evaluate(
                context,
                step_id,
                answer,
                self.handoff(context, self.handoffs[context.set_id]),
            )
        private = context.private
        state = dict(context.step_state)
        credit = {}
        if step_id == STAGES[0]:
            if (
                answer.matches == private["calibration_answer_key"]
                and answer.interpretations == CALIBRATION_READINGS
            ):
                credit["calibration"] = 2
            hash_fragment = private["provenance"]["round2_current_game_hash_fragment"]
            state["credential_verified"] = (
                answer.credential.casefold() == hash_fragment.casefold()
            )
            message = (
                "Lab opened"
                if state["credential_verified"]
                else "Visual lab opened through recovery"
            )
        elif step_id == STAGES[1]:
            canvas = context.public["canvas"]
            tolerance = private["localization_tolerance"]
            correct = answer.image_id == private["manipulated_image_id"]
            try:
                localized = evaluate_regions(
                    answer.regions,
                    self.masks[context.set_id],
                    canvas["width"],
                    canvas["height"],
                    min_recall=tolerance["min_mask_recall"],
                    min_precision=tolerance["min_brush_precision"],
                    max_fraction=tolerance["max_brush_area_fraction"],
                ).passed
            except ValueError:
                localized = False
            if correct:
                credit["image"] = 2
            if correct and localized:
                credit["localisation"] = 3
            if correct and {"ela", "noise_residual"} <= answer.readings:
                credit["corroboration"] = 2
            state["localized"] = correct and localized
            state["report"] = {
                "image_id": answer.image_id,
                "regions": answer.model_dump(mode="json")["regions"],
                "readings": sorted(answer.readings),
            }
            message = "Comparison filed"
        elif step_id == STAGES[2]:
            source = private["provenance"]
            try:
                submitted = datetime.fromisoformat(answer.modified_utc)
                expected = datetime.fromisoformat(source["modification_timestamp_utc"])
                timestamp_matches = submitted == expected
            except ValueError:
                timestamp_matches = False
            if (
                answer.file_id == source["round2_file_name"]
                and answer.account_id == source["modifying_account_id"]
                and answer.current_hash.casefold()
                == source["round2_current_game_hash_fragment"].casefold()
                and timestamp_matches
            ):
                credit["provenance"] = 1
            state["classified"] = (
                answer.classifications == private["classification_by_image_id"]
            )
            if state["classified"]:
                credit["classification"] = 2
            message = "Provenance and classifications filed"
        else:
            restored = context.step_state.get("localized") and context.step_state.get(
                "classified"
            )
            return Evaluation(
                "pass",
                {
                    "message": "Origin marker restored"
                    if restored
                    else "Origin marker recovered"
                },
                {"restore": 2} if restored else {},
                solved=True,
                state=self.handoff(context, self.handoffs[context.set_id]),
            )
        feedback = {"message": message, "credit": sum(credit.values())}
        state["previous"] = feedback
        return Evaluation(
            "pass",
            feedback,
            credit,
            next_step=Step(STAGES[STAGES.index(step_id) + 1], state),
        )


evaluator = ImageForensics()
