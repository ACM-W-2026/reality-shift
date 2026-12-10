"""Load only pinned backend data and registered source-code evaluators."""

import hashlib
import importlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, JsonValue, StringConstraints, field_validator

from app.engine.catalog import PUZZLES, ROUNDS, SET_IDS
from app.engine.evaluator import Evaluator, JSONObject
from app.engine.synthetic import SyntheticEvaluator
from app.schemas.game import Input, PuzzleId, SetId

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")]
MediaType = Literal[
    "image/png", "image/jpeg", "image/webp", "application/pdf", "text/plain"
]


class EvidenceSpec(Input):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    summary: Annotated[str, Field(min_length=1, max_length=4000)]
    asset_ids: list[Identifier]


class AssetSpec(Input):
    path: Annotated[str, Field(min_length=1, max_length=256)]
    media_type: MediaType
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

    @field_validator("path")
    @classmethod
    def local_asset(cls, path):
        if not path.startswith("assets/") or any(
            part in {"", "..", "."} for part in path.split("/")
        ):
            raise ValueError("Assets must be inside the set assets directory")
        return path


class Handoff(Input):
    solved_evidence: list[Identifier]
    recovery_evidence: Annotated[list[Identifier], Field(min_length=1)]
    recovery_text: Annotated[str, Field(min_length=1, max_length=4000)]
    recovery_state: JSONObject = Field(default_factory=dict)
    hints: list[Annotated[str, Field(min_length=1, max_length=2000)]]


class Manifest(Input):
    version: Literal[1]
    set_id: SetId
    puzzles: dict[PuzzleId, Handoff]
    evidence: dict[Identifier, EvidenceSpec]
    assets: dict[Identifier, AssetSpec]


@dataclass(frozen=True)
class SetContent:
    root: Path
    manifest: Manifest
    public: dict[PuzzleId, JSONObject]
    private: dict[PuzzleId, JSONObject]

    verified_links: JSONObject = field(default_factory=dict)

    def asset_path(self, spec: AssetSpec) -> Path:
        return contained_file(self.root, spec.path)


@dataclass(frozen=True)
class Pack:
    sets: dict[str, SetContent]
    evaluators: dict[PuzzleId, Evaluator]
    fingerprint: str
    synthetic: bool


def contained_file(root: Path, name: str) -> Path:
    path = root / name
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or resolved != path or not resolved.is_file():
        raise ValueError("Invalid private file path")
    return resolved


def asset_digest(path: Path) -> str:
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("Private asset exceeds 32 MiB")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read_object(root: Path, name: str):
    path = contained_file(root, name)
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Private JSON file exceeds 2 MiB")
    return json.loads(path.read_bytes(), parse_constant=reject_constant)


def reject_constant(_value):
    raise ValueError("Nonfinite numbers are not permitted")


class QuestionBank(Input):
    puzzles: dict[PuzzleId, dict[str, JsonValue]]


def synthetic_content(root, set_id):
    public, private, handoffs, evidence = {}, {}, {}, {}
    for i, puzzle_id in enumerate(PUZZLES, start=2 + 21 * SET_IDS.index(set_id)):
        public[puzzle_id] = {"operands": [i, 3]}
        private[puzzle_id] = {"answer": i + 3}
        asset_ids = ["synthetic-briefing"] if puzzle_id == "wordle" else []
        evidence[puzzle_id] = EvidenceSpec(
            title=f"Synthetic evidence for {puzzle_id}",
            summary=f"Rehearsal handoff for Set {set_id}.",
            asset_ids=asset_ids,
        )
        handoffs[puzzle_id] = Handoff(
            solved_evidence=[puzzle_id],
            recovery_evidence=[puzzle_id],
            recovery_text="Rehearsal evidence recovered. Continue the investigation.",
            hints=["Count up from the first operand."],
        )
    path = contained_file(root, "assets/briefing.txt")
    manifest = Manifest(
        version=1,
        set_id=set_id,
        puzzles=handoffs,
        evidence=evidence,
        assets={
            "synthetic-briefing": AssetSpec(
                path="assets/briefing.txt",
                media_type="text/plain",
                sha256=asset_digest(path),
            )
        },
    )
    return SetContent(root, manifest, public, private)


def load_pack(
    private_dir: Path, *, synthetic: bool, partial_rehearsal: bool = False
) -> Pack:
    if synthetic and partial_rehearsal:
        raise ValueError("Select only one rehearsal mode")
    if synthetic:
        configured = Path(private_dir)
        synthetic_asset = configured / "assets" / "briefing.txt"
        root = (
            configured.resolve(strict=True)
            if synthetic_asset.is_file()
            else Path(__file__).resolve().parents[2] / "fixtures" / "synthetic"
        )
        evaluators = dict.fromkeys(PUZZLES, SyntheticEvaluator())
    else:
        root = private_dir.resolve(strict=True)
        if (root / "DEVELOPMENT_ONLY").is_file() != partial_rehearsal:
            raise ValueError("Development pack marker and rehearsal mode must match")
        continuation = {
            item.id for round_id in ("r3", "r4") for item in ROUNDS[round_id]
        }
        evaluators = {
            puzzle: SyntheticEvaluator()
            if partial_rehearsal and puzzle in continuation
            else importlib.import_module(
                f"app.evaluators.{puzzle.replace('-', '_')}"
            ).evaluator
            for puzzle in PUZZLES
        }

    sets = {}
    fingerprint = {}
    for set_id in SET_IDS:
        set_root = (root / "sets" / set_id) if not synthetic else root
        if set_root.resolve(strict=True) != set_root:
            raise ValueError("Set directories must not be symlinks")
        if synthetic:
            content = synthetic_content(set_root, set_id)
        else:
            content = SetContent(
                set_root,
                Manifest.model_validate(read_object(set_root, "manifest.json")),
                QuestionBank.model_validate(
                    read_object(set_root, "public.json")
                ).puzzles,
                QuestionBank.model_validate(
                    read_object(set_root, "private.json")
                ).puzzles,
            )
        manifest = content.manifest
        if manifest.set_id != set_id or any(
            bank.keys() != PUZZLES.keys()
            for bank in (manifest.puzzles, content.public, content.private)
        ):
            raise ValueError("Each set must define all nine registered puzzles")
        for puzzle, evaluator in evaluators.items():
            evaluator.validate_content(content.public[puzzle], content.private[puzzle])
            handoff = manifest.puzzles[puzzle]
            if (
                not set(handoff.solved_evidence + handoff.recovery_evidence)
                <= manifest.evidence.keys()
            ):
                raise ValueError("Handoff references an unknown evidence ID")
        for entry in manifest.evidence.values():
            if not set(entry.asset_ids) <= manifest.assets.keys():
                raise ValueError("Evidence references an unknown asset ID")
        for asset in manifest.assets.values():
            if asset_digest(content.asset_path(asset)) != asset.sha256:
                raise ValueError("Asset checksum verification failed")
        for evaluator in evaluators.values():
            prepare = getattr(evaluator, "prepare_content", None)
            if prepare is not None:
                prepare(content)
            validate_links = getattr(evaluator, "validate_links", None)
            if validate_links is not None:
                content.verified_links.update(validate_links(content))
        fingerprint[set_id] = {
            "manifest": manifest.model_dump(mode="json"),
            "public": content.public,
            "private": content.private,
        }
        sets[set_id] = content
    encoded = json.dumps(
        fingerprint, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return Pack(
        sets,
        evaluators,
        hashlib.sha256(encoded.encode()).hexdigest(),
        synthetic or partial_rehearsal,
    )
