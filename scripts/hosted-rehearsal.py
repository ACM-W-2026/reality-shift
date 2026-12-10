"""Exercise a fresh synthetic staging event from one HTTPS client/NAT."""

import argparse
import asyncio
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

import httpx2

API = "/api/v1"
ASSET = f"{API}/evidence/assets/synthetic-briefing"


def bearer(token):
    return {"Authorization": f"Bearer {token}"} if token else {}


class Rehearsal:
    def __init__(self, http):
        self.http = http
        self.latencies = defaultdict(list)
        self.errors = Counter()
        self.stream_events = Counter()
        self.stream_attempts = 0

    async def request(self, method, path, label, *, token=None, expect=200, body=None):
        started = monotonic()
        try:
            response = await self.http.request(
                method, path, json=body, headers=bearer(token)
            )
        except httpx2.HTTPError as error:
            self.errors[f"{label}:{type(error).__name__}"] += 1
            raise RuntimeError(f"{label} transport failure") from None
        finally:
            self.latencies[label].append((monotonic() - started) * 1000)
        if response.status_code != expect:
            self.errors[f"{label}:{response.status_code}"] += 1
            raise RuntimeError(f"{label} returned HTTP {response.status_code}")
        return response

    async def get(self, route, token):
        return (await self.request("GET", API + route, route, token=token)).json()

    async def post(self, route, label, token=None, **body):
        return (
            await self.request("POST", API + route, label, token=token, body=body)
        ).json()

    async def action(self, token, action, **params):
        state = await self.get("/organiser/state", token)
        return await self.post(
            "/organiser/actions",
            action,
            token,
            action=action,
            parameters=params,
            confirmed=True,
            reason="Synthetic hosting rehearsal",
            **command(state),
        )

    async def stream(self, audience, token, ready, *, reconnecting=False):
        route = f"{API}/stream/{audience}"
        while True:
            started = monotonic()
            first_sync = True
            self.stream_attempts += 1
            try:
                async with self.http.stream(
                    "GET", route, headers=bearer(token)
                ) as response:
                    if response.status_code != 200:
                        self.errors[f"sse_{audience}:{response.status_code}"] += 1
                    else:
                        async for line in response.aiter_lines():
                            if line.startswith("event: "):
                                event = line.removeprefix("event: ")
                                self.stream_events[f"{audience}:{event}"] += 1
                                if event == "session_revoked":
                                    return
                                if event == "sync" and first_sync:
                                    first_sync = False
                                    if reconnecting or ready.is_set():
                                        self.stream_events[
                                            f"{audience}:reconnected"
                                        ] += 1
                                    if not ready.is_set():
                                        ready.set()
                                    label = (
                                        "sse_reconnect_sync_"
                                        if reconnecting
                                        else "sse_sync_"
                                    )
                                    self.latencies[f"{label}{audience}"].append(
                                        (monotonic() - started) * 1000
                                    )
            except httpx2.HTTPError as error:
                self.errors[f"sse_{audience}:{type(error).__name__}"] += 1
            self.stream_events[f"{audience}:unexpected_disconnect"] += 1
            await asyncio.sleep(2)

    def report(self):
        def stats(samples):
            values = sorted(samples)

            def percentile(q):
                return round(values[math.ceil(q * len(values)) - 1], 2)

            return {
                "n": len(values),
                "p50": percentile(0.50),
                "p95": percentile(0.95),
                "p99": percentile(0.99),
            }

        request_count = sum(
            len(samples)
            for label, samples in self.latencies.items()
            if not label.startswith(("sse_sync_", "sse_reconnect_sync_"))
        )
        request_errors = sum(
            count
            for label, count in self.errors.items()
            if not label.startswith("sse_")
        )
        return {
            "http_request_count": request_count,
            "http_error_rate": request_errors / request_count
            if request_count
            else None,
            "sse_connection_attempts": self.stream_attempts,
            "latency_ms": {
                key: stats(values) for key, values in self.latencies.items()
            },
            "unexpected_errors": dict(self.errors),
            "sse_events": dict(self.stream_events),
        }


def command(state):
    return {"request_id": str(uuid4()), "expected_revision": state["revision"]}


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


async def burst(awaitables):
    outcomes = await asyncio.gather(*awaitables, return_exceptions=True)
    failures = [outcome for outcome in outcomes if isinstance(outcome, BaseException)]
    if failures:
        raise RuntimeError(f"{len(failures)} concurrent operations failed") from None
    return outcomes


async def run(test, args):
    ready = await test.request("GET", "/health/ready", "readiness")
    if not args.local:
        require(
            ready.headers.get("X-Reality-Shift-Environment") == "staging",
            "Expected explicit staging environment",
        )
        for path in ("/dev/stream", "/docs"):
            await test.request("GET", path, "disabled_route", expect=404)
    credentials = json.loads(Path(args.organiser).read_text())
    organiser = (await test.post("/auth/organiser", "organiser_login", **credentials))[
        "access_token"
    ]
    credentials = json.loads(Path(args.projector).read_text())
    projector = (await test.post("/auth/organiser", "projector_login", **credentials))[
        "access_token"
    ]
    initial = await test.get("/organiser/state", organiser)
    if args.append:
        require(
            initial["opened_at"] is not None and initial["registered"] > 0,
            "Append mode requires an already-open synthetic event",
        )
    else:
        require(
            initial["opened_at"] is None and initial["registered"] == 0,
            "Use a fresh, closed staging event with no participants",
        )
    prior_scores = (
        Counter(
            (row["team_handle"], row["total"])
            for row in (await test.get("/leaderboard", projector))["entries"]
        )
        if args.append
        else Counter()
    )
    codes = []
    for start in range(0, args.participants, 100):
        created = await test.action(
            organiser,
            "create_teams",
            teams=[
                {"display_name": f"Hosting rehearsal {n + 1:03}"}
                for n in range(start, min(start + 100, args.participants))
            ],
        )
        codes.extend(created["credentials"])
    logins = await burst(
        test.post("/auth/team", "participant_login", code=entry["code"])
        for entry in codes
    )
    tokens = [entry["access_token"] for entry in logins]
    snapshots = await burst(test.get("/state", token) for token in tokens)
    for code, state in zip(codes, snapshots, strict=True):
        require(state["team_id"] == code["team_id"], "Participant isolation failed")
        require(
            state["phase"] == "lobby" and state["can_start"] is bool(args.append),
            "Participant lobby state was inconsistent",
        )
    if not args.append:
        await test.request(
            "POST",
            f"{API}/puzzles/wordle/start",
            "closed_lobby",
            token=tokens[0],
            body=command(snapshots[0]),
            expect=409,
        )
    await test.request(
        "GET", f"{API}/organiser/state", "isolated_admin", token=tokens[0], expect=403
    )
    await test.request(
        "GET", ASSET + "/grant", "locked_asset", token=tokens[0], expect=404
    )
    if not args.append:
        await test.action(organiser, "set_visibility", visibility="visible")

    tasks = []

    async def connect(audience, token, *, reconnecting=False):
        signal = asyncio.Event()
        task = asyncio.create_task(
            test.stream(audience, token, signal, reconnecting=reconnecting)
        )
        tasks.append(task)
        await asyncio.wait_for(signal.wait(), timeout=40)
        return task

    try:
        connections = await burst(
            connect(audience, token)
            for audience, token in [
                ("admin", organiser),
                ("board", projector),
                *(("team", token) for token in tokens),
            ]
        )
        if not args.append:
            await test.action(organiser, "open_event")
        snapshots = await burst(test.get("/state", token) for token in tokens)
        started = await burst(
            test.post("/puzzles/wordle/start", "start_puzzle", token, **command(state))
            for token, state in zip(tokens, snapshots, strict=True)
        )
        for state in started:
            require(
                state["question"]["payload"].get("rehearsal") is True
                and state["question"]["step_id"] == "sum",
                "Expected arithmetic-only synthetic content",
            )
        # A hint bought at zero points has no immediate score delta.
        # The submission check below verifies the cost is deducted from earned credit.
        hinted = await burst(
            test.post("/puzzles/wordle/hints", "hint_purchase", token, **command(state))
            for token, state in zip(tokens, started, strict=True)
        )
        require(
            all(
                result["points_delta"] == 0
                and bool(result["text"])
                and result["state"]["question"]["revealed_hints"] == [result["text"]]
                for result in hinted
            ),
            "Hint purchase was not committed consistently",
        )
        started = [result["state"] for result in hinted]
        completed = await burst(
            test.post(
                "/puzzles/wordle/submissions",
                "submit",
                token,
                step_id="sum",
                answer={"answer": sum(state["question"]["payload"]["operands"])},
                **command(state),
            )
            for token, state in zip(tokens, started, strict=True)
        )
        require(
            all(result["state"]["score"]["total"] == 15 for result in completed),
            "Unexpected score",
        )
        ranking = await test.get("/leaderboard", projector)
        require(
            len(ranking["entries"]) == initial["registered"] + args.participants
            and not (
                prior_scores
                - Counter(
                    (row["team_handle"], row["total"]) for row in ranking["entries"]
                )
            )
            and sum(row["total"] == 15 for row in ranking["entries"])
            == args.participants
            + sum(count for (_, score), count in prior_scores.items() if score == 15)
            and test.stream_events["board:leaderboard_changed"] > 0,
            "Leaderboard snapshot or live invalidation failed",
        )

        async def download(token):
            grant = (
                await test.request("GET", ASSET + "/grant", "asset_grant", token=token)
            ).json()["url"]
            require(grant.startswith(ASSET + "/content/"), "Unexpected asset URL")
            asset = await test.request("GET", grant, "asset_delivery", token=token)
            require(
                "no-store" in asset.headers.get("Cache-Control", ""), "Cached asset"
            )
            require(bool(asset.content), "Empty protected asset")
            return grant

        grants = await burst(download(token) for token in tokens)
        await test.request(
            "GET",
            grants[0],
            "cross_participant_capability",
            token=tokens[1],
            expect=404,
        )
        for connection in connections:
            connection.cancel()
        await asyncio.gather(*connections, return_exceptions=True)
        connections = await burst(
            connect(audience, token, reconnecting=True)
            for audience, token in [
                ("admin", organiser),
                ("board", projector),
                *(("team", token) for token in tokens),
            ]
        )
        require(
            test.stream_events["team:reconnected"] >= args.participants
            and test.stream_events["board:reconnected"] >= 1
            and test.stream_events["admin:reconnected"] >= 1,
            "Not all SSE sessions recovered after the interruption",
        )
        print("Observation window started", file=sys.stderr, flush=True)
        end = monotonic() + args.observe
        while monotonic() < end:
            await asyncio.sleep(min(15, end - monotonic()))
            try:
                await burst(test.get("/state", token) for token in tokens)
                await test.get("/leaderboard", projector)
                await test.get("/organiser/state", organiser)
            except RuntimeError:
                if not args.expect_restart:
                    raise
        if args.expect_restart:
            require(
                test.stream_events["team:reconnected"] >= args.participants
                and test.stream_events["board:reconnected"] >= 1
                and test.stream_events["admin:reconnected"] >= 1,
                "Expected restart and full-cohort stream recovery",
            )
        reloaded = (
            await test.post("/auth/team", "reload_login", code=codes[-1]["code"])
        )["access_token"]
        resumed = await test.get("/state", reloaded)
        require(resumed["score"]["total"] == 15, "Progress lost on reconnect/reload")
        await test.request(
            "GET", f"{API}/state", "revoked_session", token=tokens[-1], expect=401
        )
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--organiser", required=True)
    parser.add_argument("--projector", required=True)
    parser.add_argument("--participants", type=int, default=150)
    parser.add_argument(
        "--append",
        action="store_true",
        help="Add a new cohort to an already-open synthetic event",
    )
    parser.add_argument(
        "--observe", type=int, default=60, help="Hold streams for seconds"
    )
    parser.add_argument("--expect-restart", action="store_true")
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    url = urlsplit(args.origin)
    allowed = (
        url.hostname in {"localhost", "127.0.0.1"} and url.scheme == "http"
        if args.local
        else url.scheme == "https"
    )
    if (
        not allowed
        or not url.hostname
        or url.username is not None
        or url.path
        or url.query
        or url.fragment
        or not 2 <= args.participants <= 200
        or args.observe < 0
        or (args.expect_restart and args.observe < 30)
    ):
        parser.error("Use an exact HTTPS staging origin and 2–200 participants")
    async with httpx2.AsyncClient(
        base_url=args.origin,
        timeout=25,
        limits=httpx2.Limits(max_connections=2 * args.participants + 16),
        trust_env=False,
    ) as client:
        test = Rehearsal(client)
        try:
            await run(test, args)
        except (TimeoutError, RuntimeError, KeyError) as error:
            print(
                json.dumps(
                    {
                        "passed": False,
                        "participants": args.participants,
                        "append_mode": args.append,
                        **test.report(),
                    },
                    indent=2,
                )
            )
            detail = (
                str(error) if isinstance(error, RuntimeError) else type(error).__name__
            )
            parser.exit(1, f"Rehearsal failed: {detail}.\n")
        report = test.report()
        clean = not test.errors and not any(
            name.endswith("unexpected_disconnect") for name in test.stream_events
        )
        passed = clean or (
            args.expect_restart
            and any(
                name.endswith("unexpected_disconnect") for name in test.stream_events
            )
        )
        print(
            json.dumps(
                {
                    "passed": passed,
                    "participants": args.participants,
                    "append_mode": args.append,
                    **report,
                },
                indent=2,
            )
        )
        if not passed:
            parser.exit(
                1, "Unexpected transport errors or missing restart interruption.\n"
            )


if __name__ == "__main__":
    asyncio.run(main())
