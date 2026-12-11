"""Text-only alternative to the four visual forensics steps."""

from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from app.engine.evaluator import Evaluation, Projection, Step
from app.schemas.game import Input

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)
]
STEPS = ("digital-asset", "digital-findings", "digital-provenance", "digital-origin")


class Asset(Input):
    id: Text
    description: Text
    examination: Text


class ProvenanceRecord(Input):
    id: Text
    asset_id: Text
    filename: Text
    account: Text
    current_hash: Text
    modified_utc: Text


class Trace(Input):
    node: Text
    time: Text
    event: Text


class Records(Input):
    assets: Annotated[list[Asset], Field(min_length=5, max_length=5)]
    provenance: Annotated[list[ProvenanceRecord], Field(min_length=5, max_length=5)]
    trace: Annotated[list[Trace], Field(min_length=3, max_length=3)]
    components: Annotated[list[Text], Field(min_length=3, max_length=5)]


class AssetAnswer(Input):
    asset_id: Text


class FindingsAnswer(Input):
    manipulation: Text
    component: Text
    observation: Text


class ProvenanceAnswer(Input):
    filename: Text
    account: Text
    current_hash: Text


class OriginAnswer(Input):
    node: Text


class Key(Input):
    asset_id: Text
    record_id: Text
    manipulation: Text
    component: Text
    observation: Text
    origin: Text


DURATION_SECONDS = 120

ANSWERS = dict(
    zip(
        STEPS,
        (AssetAnswer, FindingsAnswer, ProvenanceAnswer, OriginAnswer),
        strict=True,
    )
)
MANIPULATIONS = {
    "copy-move": "Local copy-move duplication",
    "global-edit": "Whole-record lighting or colour change",
    "backup": "Whole-record recompression",
}
OBSERVATIONS = {
    "local-mismatch": "Matching local structures with different surrounding texture or compression",
    "global-change": "A uniform tonal change across the whole record",
    "natural-repetition": "Repeated details consistent with the documented structure",
}


def validate(public, private):
    records = Records.model_validate(public)
    key = Key.model_validate(private["digital_evidence"])
    proof = private["provenance"]
    assets = {item.id for item in records.assets}
    provenance = {item.id: item for item in records.provenance}
    if (
        len(assets) != 5
        or len(provenance) != 5
        or {item.asset_id for item in records.provenance} != assets
        or key.record_id not in provenance
        or key.manipulation not in MANIPULATIONS
        or key.observation not in OBSERVATIONS
        or key.component not in records.components
        or key.origin not in {item.node for item in records.trace}
    ):
        raise ValueError("Invalid digital evidence records")
    expected = provenance[key.record_id]
    if (
        expected.asset_id != key.asset_id
        or expected.filename != proof["round2_file_name"]
        or expected.account != proof["modifying_account_id"]
        or expected.current_hash != proof["round2_current_game_hash_fragment"]
        or datetime.fromisoformat(expected.modified_utc)
        != datetime.fromisoformat(proof["modification_timestamp_utc"])
        or sum(
            (item.filename, item.account, item.current_hash)
            == (expected.filename, expected.account, expected.current_hash)
            for item in records.provenance
        )
        != 1
    ):
        raise ValueError("Digital evidence must match one verified archive record")


def project(context, step):
    records = Records.model_validate(context.public["digital_evidence"]).model_dump()
    records.update(
        manipulation_options=MANIPULATIONS,
        observation_options=OBSERVATIONS,
        archive={
            key: value
            for key, value in context.prior_states.get("metadata-trail", {}).items()
            if key in {"file_id", "account_id", "current_hash", "modified_utc"}
        },
        selected_asset=context.step_state.get("asset_id"),
        previous=context.step_state.get("previous"),
    )
    return Projection(
        "Compare examination and archive records, then identify the earliest session origin.",
        records,
    )


def evaluate(context, step, answer, handoff):
    key = Key.model_validate(context.private["digital_evidence"])
    state = dict(context.step_state)
    credit = {}
    if step == "digital-asset":
        state["asset_id"] = answer.asset_id
        if answer.asset_id == key.asset_id:
            credit["asset"] = 2
    elif step == "digital-findings":
        state["report"] = answer.model_dump()
        for field, points in (
            ("manipulation", 3),
            ("component", 2),
            ("observation", 2),
        ):
            if getattr(answer, field) == getattr(key, field):
                credit[field] = points
    elif step == "digital-provenance":
        proof = context.private["provenance"]
        for field, source in (
            ("filename", "round2_file_name"),
            ("account", "modifying_account_id"),
            ("current_hash", "round2_current_game_hash_fragment"),
        ):
            if getattr(answer, field).casefold() == proof[source].casefold():
                credit[field] = 1
    else:
        if answer.node == key.origin:
            credit["origin"] = 2
        return Evaluation(
            "pass",
            {"message": "Investigation filed. Verified records added to the journal."},
            credit,
            solved=True,
            state=handoff,
        )
    feedback = {"message": "Response recorded.", "credit": sum(credit.values())}
    state["previous"] = feedback
    return Evaluation(
        "pass",
        feedback,
        credit,
        next_step=Step(STEPS[STEPS.index(step) + 1], state, keep_deadline=True),
    )
