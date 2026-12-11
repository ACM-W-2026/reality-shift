"""Final evidence selection, accusation, and original codeword."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field

from app.engine.evaluator import Evaluation, Projection, Step
from app.schemas.game import Input

Identifier = Annotated[str, Field(min_length=1, max_length=160)]


class Selection(Input):
    card_ids: Annotated[list[Identifier], Field(max_length=8)]


class Accusation(Input):
    culprit: Identifier


class Codeword(Input):
    codeword: Annotated[str, Field(min_length=1, max_length=64)]


class ControlRecord(Input):
    controller: Identifier
    authority: Literal["Archive write", "Read only"]
    valid_from_utc: date
    valid_through_utc: date


def normalized_name(value):
    return " ".join(value.casefold().split())


class EvidenceSeal:
    preserve_recovery_credit = True

    def validate_content(self, public, private):
        cards = public["cards"]
        ids = [card["card_id"] for card in cards]
        valid = private["required_valid_card_ids"]
        if (
            len(ids) != 8
            or len(set(ids)) != 8
            or len(valid) != 5
            or len(set(valid)) != 5
            or not set(valid) <= set(ids)
        ):
            raise ValueError("Evidence board requires eight cards and five valid IDs")
        if not isinstance(private["culprit"], str) or not private["culprit"].strip():
            raise ValueError("Missing culprit")
        for card in cards:
            if (
                set(card) != {"card_id", "title", "content"}
                or not isinstance(card["card_id"], str)
                or not isinstance(card["title"], str)
                or not isinstance(card["content"], dict)
            ):
                raise ValueError("Invalid participant-facing card")
        self.validate_control_history(cards, private)

    def validate_control_history(self, cards, private):
        histories = [
            card["content"] for card in cards if "control_history" in card["content"]
        ]
        if not histories:
            return
        if len(histories) != 1:
            raise ValueError("Expected one account control history")
        history = histories[0]
        registry = private["registry"]
        incident = datetime.fromisoformat(registry["audit_record"]["modified_utc"])
        records = [
            ControlRecord.model_validate(entry) for entry in history["control_history"]
        ]
        names = {normalized_name(record.controller) for record in records}
        expected = normalized_name(private["culprit"])
        if (
            history["access_account_id"] != registry["account_id"]
            or history["registered_organisation"] != registry["registered_organisation"]
            or datetime.fromisoformat(history["incident_timestamp_utc"]) != incident
            or len(records) != len(names)
            or len(records) < 3
            or any(
                record.valid_from_utc > record.valid_through_utc for record in records
            )
            or [
                normalized_name(record.controller)
                for record in records
                if record.authority == "Archive write"
                and record.valid_from_utc <= incident.date() <= record.valid_through_utc
            ]
            != [expected]
            or any(
                normalized_name(alias) in names - {expected}
                for alias in private.get("culprit_aliases", [])
            )
        ):
            raise ValueError(
                "Control history must establish one authorised controller at the incident"
            )

    def suspects(self, public):
        names = public.get("suspects", [])
        for card in public["cards"]:
            if "control_history" in card["content"]:
                names = [
                    record["controller"]
                    for record in card["content"]["control_history"]
                ]
                break
        return sorted(names, key=str.casefold)

    def validate_links(self, content):
        image = content.private["image-forensics"]
        proof = image["provenance"]
        registry = content.private["evidence-seal"]["registry"]
        audit, control = registry["audit_record"], registry["control_record"]
        asset_id = proof["round3_image_asset_id"]
        account = proof["modifying_account_id"]
        file = proof["round2_file_name"]
        stamp = datetime.fromisoformat(proof["modification_timestamp_utc"])
        image_b = [
            entry
            for entry in content.public["image-forensics"]["images"]
            if entry["image_id"] == image["manipulated_image_id"]
        ]
        matching_records = [
            entry
            for entry in content.public["metadata-trail"]["files"]
            if entry["filename"] == file
            and entry["modified_by"] == account
            and datetime.fromisoformat(entry["modified_utc"]) == stamp
            and entry["hash_before"] == proof["round2_original_game_hash_fragment"]
            and entry["hash_after"] == proof["round2_current_game_hash_fragment"]
            and entry["hash_before"] != entry["hash_after"]
        ]
        if not (
            proof["investigation_set"] == content.manifest.set_id
            and proof["relationship_status"] == "verified"
            and len(image_b) == 1
            and image_b[0]["asset_id"] == asset_id
            and content.manifest.assets[asset_id].sha256
            == proof["round3_image_binary_sha256"]
            and len(matching_records) == 1
            and account
            == registry["account_id"]
            == audit["account_id"]
            == control["account_id"]
            and file == audit["file_name"]
            and stamp == datetime.fromisoformat(audit["modified_utc"])
            and proof["provenance_event_id"] == audit["image_provenance_event_id"]
            and registry["control_or_delegation_record_id"] == control["id"]
            and registry["audit_reference"]
            == audit["audit_reference"]
            == control["audit_reference"]
            and registry["controlling_authority"] == control["controller"]
        ):
            raise ValueError("Round 4 evidence provenance or registry linkage failed")
        return {
            "image_provenance": {
                "file_id": file,
                "account_id": account,
                "modified_utc": stamp.isoformat(),
                "current_hash": proof["round2_current_game_hash_fragment"],
                "asset_id": asset_id,
                "event_id": proof["provenance_event_id"],
            }
        }

    def public_card(self, context, card):
        content = dict(card["content"])
        content.pop("audit_reference", None)
        if "match_status" in content:
            proof = context.verified_links.get("image_provenance", {})
            metadata = context.prior_states.get("metadata-trail", {})
            stamp = metadata.get("modified_utc")
            linked = (
                bool(proof)
                and all(
                    metadata.get(key) == proof[key]
                    for key in ("file_id", "account_id", "current_hash")
                )
                and isinstance(stamp, str)
                and datetime.fromisoformat(stamp)
                == datetime.fromisoformat(proof["modified_utc"])
                and bool(
                    {proof["asset_id"], proof["event_id"]}
                    & set(
                        context.prior_states.get("image-forensics", {}).get(
                            "record_ids", []
                        )
                    )
                )
            )
            if not linked:
                content["match_status"] = "unverified"
        return {"card_id": card["card_id"], "title": card["title"], "content": content}

    def recover_state(self, context, fallback, *, timed_out):
        for key in (
            "selected_card_ids",
            "accusation",
            "accusation_correct",
            "codeword_correct",
        ):
            if key in context.step_state:
                fallback[key] = context.step_state[key]
        return fallback

    def start(self, context):
        return Step("evidence-selection")

    def project(self, context, step_id):
        return Projection(
            "Correlate the investigation records before sealing your conclusion.",
            {
                "step": step_id,
                "presentation": "source" if "source" in context.history else "content",
                "earned_route": {
                    "route": context.prior_states.get("dijkstra", {}).get("route"),
                    "cost": context.prior_states.get("dijkstra", {}).get("cost"),
                },
                "cards": [
                    self.public_card(context, card) for card in context.public["cards"]
                ],
                "selected_card_ids": context.step_state.get("selected_card_ids", []),
                "suspects": self.suspects(context.public)
                if step_id == "accusation"
                else [],
            },
        )

    def answer_model(self, step_id):
        return {
            "evidence-selection": Selection,
            "accusation": Accusation,
            "original-codeword": Codeword,
        }[step_id]

    def evaluate(self, context, step_id, answer):
        state = dict(context.step_state)
        if step_id == "evidence-selection":
            ids = answer.card_ids
            if len(ids) != len(set(ids)) or not set(ids) <= {
                card["card_id"] for card in context.public["cards"]
            }:
                return Evaluation(
                    "fail", {"message": "Choose distinct cards from the board."}
                )
            state["selected_card_ids"] = ids
            components = (
                {"evidence-selection": 2}
                if set(ids) == set(context.private["required_valid_card_ids"])
                else {}
            )
            return Evaluation(
                "pass", components=components, next_step=Step("accusation", state)
            )
        if step_id == "accusation":
            state["accusation"] = answer.culprit
            state["accusation_correct"] = normalized_name(answer.culprit) in {
                normalized_name(name)
                for name in (
                    context.private["culprit"],
                    *context.private.get("culprit_aliases", []),
                )
            }
            components = {"accusation": 3} if state["accusation_correct"] else {}
            return Evaluation(
                "pass",
                components=components,
                next_step=Step("original-codeword", state),
            )
        original = context.prior_states["wordle"]["codeword"]
        state["codeword_correct"] = (
            answer.codeword.strip().casefold() == original.strip().casefold()
        )
        components = {"original-codeword": 1} if state["codeword_correct"] else {}
        return Evaluation(
            "pass",
            {"message": "Investigation sealed."},
            components,
            solved=True,
            state=state,
        )


evaluator = EvidenceSeal()
