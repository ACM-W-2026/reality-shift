"""Round 1 timeline and dependency reconstruction."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import Field

from app.engine.evaluator import Context, Evaluation, Projection, Step
from app.schemas.game import Input

RecordId = Annotated[str, Field(min_length=1, max_length=32)]
Timestamp = Annotated[str, Field(min_length=1, max_length=40)]
Order = Annotated[list[RecordId], Field(min_length=6, max_length=6)]


class Timeline(Input):
    timestamps_utc: Annotated[
        dict[RecordId, Timestamp], Field(min_length=6, max_length=6)
    ]
    order: Order
    latest_timestamp_utc: Timestamp


class Edge(Input):
    # The pack and browser use literal "from" and "to" keys.
    origin: RecordId = Field(alias="from")
    destination: RecordId = Field(alias="to")


class Dependencies(Input):
    edges: Annotated[list[Edge], Field(min_length=6, max_length=6)]
    order: Order


class Properties(Input):
    source: RecordId
    sink: RecordId
    in_degree_2_record: RecordId


def utc_timestamp(value: str, *, require_utc: bool = False) -> str:
    instant = datetime.fromisoformat(value.strip())
    offset = instant.utcoffset()
    if offset is None or (require_utc and offset != timedelta(0)):
        raise ValueError("Timestamp must include the required UTC offset")
    normalized = instant.astimezone(UTC)
    return normalized.isoformat().replace("+00:00", "Z")


def timestamps(private):
    return {record["id"]: utc_timestamp(record["utc"]) for record in private["records"]}


def edges(private):
    return {(edge["from"], edge["to"]) for edge in private["edges"]}


def valid_order(order, nodes, links):
    if len(order) != len(nodes) or set(order) != nodes:
        return False
    position = {node: index for index, node in enumerate(order)}
    return all(
        position[origin] < position[destination] for origin, destination in links
    )


def graph_properties(nodes, links):
    sources = [node for node in nodes if all(node != end for _, end in links)]
    sinks = [node for node in nodes if all(node != start for start, _ in links)]
    merges = [node for node in nodes if sum(node == end for _, end in links) == 2]
    if any(len(group) != 1 for group in (sources, sinks, merges)):
        raise ValueError("Graph properties must have unique answers")
    return {"source": sources[0], "sink": sinks[0], "in_degree_2_record": merges[0]}


MODELS = {"timeline": Timeline, "dependencies": Dependencies, "properties": Properties}
INSTRUCTIONS = {
    "timeline": "Normalize the six record timestamps to UTC, arrange them earliest to latest, and identify the latest timestamp.",
    "dependencies": "Use the clues to reconstruct the six directed dependencies and submit a valid dependency order.",
    "properties": "Identify the source, the sink, and the record with two incoming dependencies.",
}


class TopologicalSort:
    def validate_content(self, public, private):
        records = public["records"]
        clues = public["dependency_clues"]
        for record in records:
            if (
                not isinstance(record["record_id"], str)
                or not 1 <= len(record["record_id"]) <= 32
                or any(
                    not isinstance(record[key], str) or not record[key].strip()
                    for key in ("name", "raw_timestamp")
                )
            ):
                raise ValueError("Invalid public timeline record")
        if not clues or any(
            not isinstance(clue["text"], str) or not clue["text"].strip()
            for clue in clues
        ):
            raise ValueError("Public dependency clues are required")
        shown = {record["record_id"] for record in records}
        times = timestamps(private)
        links = edges(private)
        if (
            len(records) != 6
            or len(private["records"]) != 6
            or len(shown) != 6
            or set(times) != shown
            or len(set(times.values())) != 6
            or len(private["edges"]) != 6
            or len(links) != 6
            or any(start not in shown or end not in shown for start, end in links)
        ):
            raise ValueError(
                "Timeline requires six distinct records, timestamps and edges"
            )
        remaining = set(shown)
        while remaining:
            ready = remaining - {end for start, end in links if start in remaining}
            if not ready:
                raise ValueError("Dependencies must be acyclic")
            remaining -= ready
        graph_properties(shown, links)
        if (
            not isinstance(private["timeline_key"], str)
            or not private["timeline_key"].strip()
        ):
            raise ValueError("A timeline key is required")

    def start(self, context: Context):
        return Step("timeline")

    def project(self, context: Context, step_id: str):
        records = [
            {key: record[key] for key in ("record_id", "name", "raw_timestamp")}
            | ({"timezone": record["timezone"]} if "timezone" in record else {})
            for record in sorted(
                context.public["records"], key=lambda record: record["record_id"]
            )
        ]
        payload = {"records": records}
        if step_id == "dependencies":
            payload["clues"] = [
                clue["text"] for clue in context.public["dependency_clues"]
            ]
        if step_id == "properties":
            payload["edges"] = context.step_state["edges"]
        return Projection(INSTRUCTIONS[step_id], payload)

    def answer_model(self, step_id: str):
        return MODELS[step_id]

    def evaluate(self, context: Context, step_id: str, answer):
        times = timestamps(context.private)
        links = edges(context.private)
        if step_id == "timeline":
            order = sorted(times, key=lambda node: datetime.fromisoformat(times[node]))
            try:
                submitted = {
                    node: utc_timestamp(value, require_utc=True)
                    for node, value in answer.timestamps_utc.items()
                }
                latest = utc_timestamp(answer.latest_timestamp_utc, require_utc=True)
            except (ValueError, OverflowError):
                return Evaluation(
                    "fail", {"message": "Check the ISO 8601 format and UTC offset."}
                )
            if (
                submitted == times
                and answer.order == order
                and latest == times[order[-1]]
            ):
                return Evaluation(
                    "pass",
                    {"message": "Timeline recovered."},
                    {"timeline": 2},
                    next_step=Step("dependencies", {"timestamps_utc": times}),
                )
            return Evaluation(
                "fail",
                {
                    "message": "Check the timestamps, chronological order, and latest record."
                },
            )

        if step_id == "dependencies":
            submitted = {(edge.origin, edge.destination) for edge in answer.edges}
            if submitted == links and valid_order(answer.order, set(times), links):
                state = context.step_state | {
                    "edges": [edge.model_dump(by_alias=True) for edge in answer.edges]
                }
                return Evaluation(
                    "pass",
                    {"message": "Dependencies recovered."},
                    {"dependencies": 5},
                    next_step=Step("properties", state),
                )
            return Evaluation(
                "fail",
                {
                    "message": "Check the edges and make sure each prerequisite appears before its dependent."
                },
            )

        if answer.model_dump() == graph_properties(set(times), links):
            return Evaluation(
                "pass",
                {"message": "Timeline key recovered."},
                {"properties": 3},
                solved=True,
                state={
                    "timeline_key": context.private["timeline_key"],
                    "timestamps_utc": times,
                },
            )
        return Evaluation(
            "fail",
            {"message": "Check the incoming and outgoing edges for each record."},
        )


evaluator = TopologicalSort()
