"""Server-authoritative Dijkstra step-through for Round 4."""

from typing import Annotated

from pydantic import Field

from app.engine.evaluator import Context, Evaluation, Projection, Step
from app.evaluators.access_network import Node, key, parse_edges
from app.schemas.game import Input

NODES = tuple("ABCDEF")
Distance = Annotated[int, Field(strict=True, ge=0, le=100000)] | None


class Table(Input):
    distances: dict[Node, Distance]
    predecessors: dict[Node, Node | None]
    settled: list[Node]


class Selection(Input):
    node: Node


class Relaxation(Input):
    distances: dict[Node, Distance]
    predecessors: dict[Node, Node | None]


class FinalRoute(Input):
    route: list[Node]
    cost: Distance
    predecessors: dict[Node, Node | None]


def graph(context):
    return parse_edges(context.prior_states["access-network"]["edges"])


def relax(state, node, edges):
    distances = dict(state["distances"])
    predecessors = dict(state["predecessors"])
    calculations = []
    for edge in sorted(edges, key=key):
        if node not in (edge.origin, edge.destination):
            continue
        other = edge.destination if edge.origin == node else edge.origin
        if other in state["settled"] or distances[node] is None:
            continue
        candidate = distances[node] + edge.weight
        previous = distances[other]
        improved = previous is None or candidate < previous
        calculations.append(
            {
                "node": other,
                "weight": edge.weight,
                "candidate": candidate,
                "previous": previous,
                "improved": improved,
            }
        )
        if improved:
            distances[other], predecessors[other] = candidate, node
    return distances, predecessors, calculations


def shortest(edges, source, trace=None):
    state = {
        "distances": {n: 0 if n == source else None for n in NODES},
        "predecessors": dict.fromkeys(NODES),
        "settled": [],
    }
    while len(state["settled"]) < len(NODES):
        remaining = [n for n in NODES if n not in state["settled"]]
        node = min(
            remaining,
            key=lambda n: (
                state["distances"][n] is None,
                state["distances"][n] or 0,
                n,
            ),
        )
        state["settled"].append(node)
        state["distances"], state["predecessors"], calculations = relax(
            state, node, edges
        )
        if trace is not None:
            trace.append(
                (node, state["distances"], state["predecessors"], calculations)
            )
    route = []
    node = "F"
    if state["distances"][node] is not None:
        while node is not None:
            route.append(node)
            node = state["predecessors"][node]
        route.reverse()
    return route, state["distances"]["F"], state["predecessors"]


class Dijkstra:
    preserve_recovery_credit = True
    counts_mistakes = True

    def validate_content(self, public, private):
        if (
            public["nodes"] != list(NODES)
            or private["source"] != "A"
            or private["destination"] != "F"
        ):
            raise ValueError("Invalid Dijkstra endpoints or nodes")
        edges = parse_edges(private["graph"])
        if (
            len(edges) != 9
            or len(
                {
                    c["settled_node"]
                    for c in private["designated_relaxation_checkpoints"]
                }
            )
            != 2
            or not {
                c["settled_node"] for c in private["designated_relaxation_checkpoints"]
            }
            <= set(NODES) - {"A"}
        ):
            raise ValueError("Invalid graph or checkpoints")
        trace = []
        route, cost, predecessors = shortest(edges, "A", trace)
        if cost is None:
            raise ValueError("Destination must be reachable")
        if official := private.get("answer_key"):
            actual = [(n, d, p) for n, d, p, _ in trace]
            expected = [
                (row["node"], row["distances_after"], row["predecessors_after"])
                for row in official["trace"]
            ]
            if (
                actual != expected
                or [row[0] for row in actual] != official["settlement_order"]
                or actual[-1][1] != official["distances"]
                or (route, cost, predecessors)
                != (official["route"], official["cost"], official["predecessors"])
            ):
                raise ValueError("Packaged Dijkstra trace disagrees with graph")
            for check in private["designated_relaxation_checkpoints"]:
                node, _, _, calculations = next(
                    row for row in trace if row[0] == check["settled_node"]
                )
                if check["predecessor"] != node or not any(
                    item["improved"]
                    and item["node"] == check["target_node"]
                    and item["previous"] == check["old_distance"]
                    and item["candidate"] == check["new_distance"]
                    for item in calculations
                ):
                    raise ValueError(
                        "Packaged relaxation checkpoint disagrees with graph"
                    )

    def recover_state(self, context, fallback, *, timed_out):
        for name in ("mistakes", "source"):
            if name in context.step_state:
                fallback[name] = context.step_state[name]
        return fallback

    def start(self, context: Context):
        source = context.private["source"]
        edges = graph(context)
        if {key(e) for e in edges} != {
            key(e) for e in parse_edges(context.private["graph"])
        }:
            raise ValueError("Network handoff does not match private graph")
        return Step("initialize", {"source": source, "mistakes": 0})

    def project(self, context: Context, step_id: str):
        state = context.step_state
        payload = {
            "source": state["source"],
            "nodes": list(NODES),
            "destination": "F",
            "edges": [e.model_dump(by_alias=True) for e in graph(context)],
            "mistakes": state.get("mistakes", 0),
            "step": step_id,
        }
        for name in ("distances", "predecessors", "settled", "calculations"):
            if name in state:
                payload[name] = state[name]
        if step_id.startswith("relaxation-"):
            payload["calculations"] = [
                {k: item[k] for k in ("node", "weight", "candidate", "previous")}
                for item in state["calculations"]
            ]
        return Projection(
            "Use alphabetical order for tied distances. Keep the existing predecessor for equal or longer candidates.",
            payload,
        )

    def answer_model(self, step_id):
        if step_id == "initialize":
            return Table
        if step_id.startswith("settle-"):
            return Selection
        if step_id.startswith("relaxation-"):
            return Relaxation
        return FinalRoute

    def is_exhausted(self, context):
        return context.step_state.get("mistakes", 0) >= 3

    def fail(self, state):
        return Evaluation(
            "fail",
            {"message": "That submission is incorrect."},
            state={**state, "mistakes": state.get("mistakes", 0) + 1},
        )

    def evaluate(self, context, step_id, answer):
        state = dict(context.step_state)
        edges = graph(context)
        if step_id == "initialize":
            expected = {n: 0 if n == state["source"] else None for n in NODES}
            if (
                answer.distances != expected
                or answer.predecessors != dict.fromkeys(NODES)
                or answer.settled
            ):
                return self.fail(state)
            state.update(
                distances=expected,
                predecessors=dict.fromkeys(NODES),
                settled=[state["source"]],
            )
            state["distances"], state["predecessors"], state["calculations"] = relax(
                state, state["source"], edges
            )
            return Evaluation(
                "pass",
                {"message": "Source settled and neighbouring distances updated."},
                components={"initialization": 1},
                next_step=Step("settle-1", state),
            )
        if step_id.startswith("settle-"):
            remaining = [n for n in NODES if n not in state["settled"]]
            node = min(
                remaining,
                key=lambda n: (
                    state["distances"][n] is None,
                    state["distances"][n] or 0,
                    n,
                ),
            )
            if answer.node != node:
                return self.fail(state)
            state["settled"] = [*state["settled"], node]
            distances, predecessors, calculations = relax(state, node, edges)
            state["calculations"] = calculations
            index = int(step_id.split("-")[1])
            components = {f"settlement-{index}": 1}
            checkpoints = [
                c["settled_node"]
                for c in context.private["designated_relaxation_checkpoints"]
            ]
            if node in checkpoints:
                state["pending_distances"], state["pending_predecessors"] = (
                    distances,
                    predecessors,
                )
                return Evaluation(
                    "pass",
                    components=components,
                    next_step=Step(f"relaxation-{checkpoints.index(node) + 1}", state),
                )
            state["distances"], state["predecessors"] = distances, predecessors
            return Evaluation(
                "pass",
                components=components,
                next_step=Step(
                    "final-route" if index == 5 else f"settle-{index + 1}", state
                ),
            )
        if step_id.startswith("relaxation-"):
            if (
                answer.distances != state["pending_distances"]
                or answer.predecessors != state["pending_predecessors"]
            ):
                return self.fail(state)
            state["distances"] = state.pop("pending_distances")
            state["predecessors"] = state.pop("pending_predecessors")
            index = len(state["settled"]) - 1
            return Evaluation(
                "pass",
                components={step_id: 1},
                next_step=Step(
                    "final-route" if index == 5 else f"settle-{index + 1}", state
                ),
            )
        route, cost, predecessors = shortest(edges, context.private["source"])
        components = {}
        if state["source"] == context.private["source"] and answer.route == route:
            components["final-route"] = 1
        if state["source"] == context.private["source"] and answer.cost == cost:
            components["final-cost"] = 1
        if (
            state["source"] == context.private["source"]
            and answer.predecessors == predecessors
        ):
            components["final-predecessors"] = 1
        state.update(route=answer.route, cost=answer.cost)
        selected_route, selected_cost, selected_predecessors = shortest(
            edges, state["source"]
        )
        if (answer.route, answer.cost, answer.predecessors) != (
            selected_route,
            selected_cost,
            selected_predecessors,
        ):
            state["mistakes"] = state.get("mistakes", 0) + 1
            return Evaluation(
                "partial" if components else "fail",
                {"message": "Review the final route, cost, and predecessor table."},
                components,
                state=state,
            )
        return Evaluation(
            "pass", {"message": "Route filed."}, components, solved=True, state=state
        )


evaluator = Dijkstra()
