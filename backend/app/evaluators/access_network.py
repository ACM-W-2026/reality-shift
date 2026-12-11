"""Reconstruct the undirected access network from an event's private pack."""

from typing import Annotated

from pydantic import Field

from app.engine.evaluator import Context, Evaluation, Projection, Step
from app.schemas.game import Input

Node = Annotated[str, Field(pattern=r"^[A-F]$")]


class Edge(Input):
    origin: Node = Field(alias="from")
    destination: Node = Field(alias="to")
    weight: Annotated[int, Field(strict=True, gt=0, le=10000)]


def key(edge):
    a, b = sorted((edge.origin, edge.destination))
    return a, b, edge.weight


def parse_edges(values):
    edges = [Edge.model_validate(value) for value in values]
    if any(e.origin == e.destination for e in edges):
        raise ValueError("Self-loops are not permitted")
    pairs = [tuple(sorted((e.origin, e.destination))) for e in edges]
    if len(pairs) != len(set(pairs)):
        raise ValueError("Duplicate undirected edge")
    return edges


class Verification(Input):
    origin_log: Annotated[str, Field(min_length=1, max_length=40)]
    destination_log: Annotated[str, Field(min_length=1, max_length=40)]


class Reconstruction(Input):
    genuine: Annotated[list[Edge], Field(max_length=12)]
    rejected: Annotated[list[Edge], Field(max_length=12)]
    source: Node


class AccessNetwork:
    preserve_recovery_credit = True
    filing_limit = 2

    def validate_content(self, public, private):
        candidates = parse_edges(public["candidates"])
        genuine = parse_edges(private["genuine"])
        if len(candidates) != 12 or len(genuine) != 9:
            raise ValueError("Expected twelve candidates and nine genuine edges")
        if not {key(e) for e in genuine} <= {key(e) for e in candidates}:
            raise ValueError("Genuine weighted edges must be candidates")
        if private["source"] not in "ABCDEF" or len(private["source"]) != 1:
            raise ValueError("Invalid source")
        if "verification" in public:
            logs = [
                Verification.model_validate(record) for record in public["verification"]
            ]
            if len(logs) != len(candidates) or {
                key(edge)
                for edge, log in zip(candidates, logs, strict=True)
                if log.origin_log == log.destination_log
            } != {key(edge) for edge in genuine}:
                raise ValueError(
                    "Network verification records do not establish the genuine edges"
                )

    def recover_state(self, context, fallback, *, timed_out):
        return {
            **fallback,
            "selected_source": context.private["source"],
            "edges": [
                edge.model_dump(by_alias=True)
                for edge in parse_edges(context.private["genuine"])
            ],
        }

    def start(self, context: Context):
        return Step("reconstruction")

    def project(self, context: Context, step_id: str):
        return Projection(
            "Identify the nine genuine connections and reject the three misleading connections. Use the recovered breach-origin marker to select the source.",
            {
                "last_filing": context.step_state.get("last_filing"),
                "candidates": [
                    e.model_dump(by_alias=True)
                    for e in parse_edges(context.public["candidates"])
                ],
                **(
                    {
                        "verification": [
                            Verification.model_validate(log).model_dump()
                            for log in context.public["verification"]
                        ]
                    }
                    if "verification" in context.public
                    else {}
                ),
                "origin_marker": context.prior_states.get("image-forensics", {}).get(
                    "origin_node_id"
                ),
                "presentation": "source" if "source" in context.history else "content",
            },
        )

    def answer_model(self, step_id: str):
        return Reconstruction

    def is_exhausted(self, context: Context):
        return self.filings_used(context) >= self.filing_limit

    def filings_used(self, context):
        return context.step_state.get(
            "filings", int(bool(context.step_state.get("filed")))
        )

    def evaluate(self, context: Context, step_id: str, answer: Reconstruction):
        candidates = parse_edges(context.public["candidates"])
        genuine = parse_edges(context.private["genuine"])
        expected = {key(e) for e in genuine}
        decoys = {key(e) for e in candidates} - expected
        selected = [key(e) for e in answer.genuine]
        rejected = [key(e) for e in answer.rejected]
        components = {}
        if len(selected) == 9 and set(selected) == expected:
            components["genuine-edges"] = 1
        if len(rejected) == 3 and set(rejected) == decoys:
            components["decoy-edges"] = 1
        if answer.source == context.private["source"]:
            components["breach-origin"] = 1
        filings = self.filings_used(context) + 1
        state = {"filed": True, "filings": filings, "selected_source": answer.source}
        if len(components) == 3:
            state["edges"] = [e.model_dump(by_alias=True) for e in genuine]
            return Evaluation(
                "pass",
                {"message": "Network reconstruction filed."},
                components,
                solved=True,
                state=state,
            )
        state["last_filing"] = {
            "source": answer.source,
            "classifications": [
                "genuine"
                if key(edge) in selected and key(edge) not in rejected
                else "rejected"
                if key(edge) in rejected and key(edge) not in selected
                else None
                for edge in candidates
            ],
        }
        if filings < self.filing_limit:
            return Evaluation(
                "fail",
                {
                    "message": "The filing did not match the records. Review your selections and file once more."
                },
                state=state,
            )
        return Evaluation(
            "partial" if components else "fail",
            {"message": "Network filed. Request assistance to continue."},
            components,
            state=state,
        )


evaluator = AccessNetwork()
