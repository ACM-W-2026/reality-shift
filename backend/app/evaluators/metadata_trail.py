from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from app.engine.evaluator import Context, Evaluation, JSONObject, Projection, Step

Identifier = Annotated[
    str, StringConstraints(strict=True, min_length=1, max_length=160)
]
ClockTime = Annotated[
    str, StringConstraints(strict=True, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
]
TIMESTAMP = TypeAdapter(AwareDatetime)


class Record(BaseModel):
    filename: Identifier
    modified_utc: AwareDatetime
    modified_by: Identifier
    hash_before: Identifier
    hash_after: Identifier
    history: (
        Identifier | Annotated[list[Identifier], Field(min_length=1, max_length=20)]
    )


Records = TypeAdapter(Annotated[list[Record], Field(min_length=7, max_length=7)])


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lock_time_utc: ClockTime
    suspect_file: Identifier
    backup_file: Identifier
    account_id: Identifier

    @model_validator(mode="after")
    def distinct_files(self):
        if self.suspect_file == self.backup_file:
            raise ValueError("Select different files for the write and backup touch.")
        return self


def normalized_timestamps(context: Context) -> list[datetime]:
    timestamps = context.prior_states["topological-sort"]["timestamps_utc"]
    return [
        TIMESTAMP.validate_python(value).astimezone(UTC)
        for value in timestamps.values()
    ]


def archive_lock(context: Context) -> datetime:
    return max(normalized_timestamps(context)) + timedelta(minutes=20)


def records(public: JSONObject) -> list[Record]:
    return Records.validate_python(public.get("files"))


class MetadataTrail:
    def validate_content(self, public: JSONObject, private: JSONObject) -> None:
        files = records(public)
        if len({record.filename for record in files}) != 7:
            raise ValueError("Archive filenames must be unique.")
        if sum(record.hash_before != record.hash_after for record in files) != 1:
            raise ValueError(
                "The archive requires exactly one content-changing record."
            )

    def start(self, context: Context) -> Step:
        self.targets(context)
        return Step("findings")

    def targets(self, context: Context) -> tuple[datetime, Record, Record]:
        lock = archive_lock(context)
        files = [
            record for record in records(context.public) if record.modified_utc > lock
        ]
        (suspect,) = (
            record for record in files if record.hash_before != record.hash_after
        )
        (backup,) = (
            record for record in files if record.hash_before == record.hash_after
        )
        return lock, suspect, backup

    def project(self, context: Context, step_id: str) -> Projection:
        return Projection(
            "Add 20 minutes to the latest normalized Round 1 timestamp to determine "
            "the archive lock. Find the content-changing write and the backup touch after the lock.",
            {
                "presentation": "divergent"
                if "divergent" in context.history
                else "original",
                "timeline_utc": [
                    stamp.isoformat() for stamp in normalized_timestamps(context)
                ],
                "files": [
                    record.model_dump(mode="json") for record in records(context.public)
                ],
                "feedback": context.step_state.get("feedback"),
            },
        )

    def answer_model(self, step_id: str) -> type[BaseModel]:
        return Finding

    def is_exhausted(self, context: Context) -> bool:
        return "feedback" in context.step_state

    def evaluate(self, context: Context, step_id: str, answer: Finding) -> Evaluation:
        if self.is_exhausted(context) or "file_id" in context.step_state:
            return Evaluation(
                "fail",
                {"message": "Findings already filed. Request assistance to proceed."},
            )

        files = records(context.public)
        filenames = {record.filename for record in files}
        accounts = {record.modified_by for record in files}
        if (
            not {answer.suspect_file, answer.backup_file} <= filenames
            or answer.account_id not in accounts
        ):
            return Evaluation(
                "fail", {"message": "Use files and accounts from the archive."}
            )

        lock, suspect, backup = self.targets(context)
        components = {}
        if answer.lock_time_utc == lock.strftime("%H:%M"):
            components["archive-lock"] = 2
        if answer.suspect_file == suspect.filename:
            components["suspicious-write"] = 2
        if answer.backup_file == backup.filename:
            components["backup-touch"] = 1
        if answer.account_id == suspect.modified_by:
            components["modifying-account"] = 1

        if len(components) == 4:
            return Evaluation(
                "pass",
                {
                    "message": "Provenance filed. The current hash is the lab credential."
                },
                components,
                solved=True,
                state={
                    "file_id": suspect.filename,
                    "account_id": suspect.modified_by,
                    "current_hash": suspect.hash_after,
                    "modified_utc": suspect.modified_utc.astimezone(UTC).isoformat(),
                },
            )

        feedback = {
            "message": "Findings filed. Request assistance to recover the remaining evidence."
        }
        return Evaluation(
            "partial" if components else "fail",
            feedback,
            components,
            state={"feedback": feedback},
        )


evaluator = MetadataTrail()
