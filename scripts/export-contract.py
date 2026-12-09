"""Export the planned API separately from the executable foundation OpenAPI."""

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, Response

from app.schemas import game
from app.schemas.common import ErrorResponse

router = APIRouter(
    prefix="/api/v1",
    responses={
        code: {"model": ErrorResponse}
        for code in (400, 401, 403, 404, 409, 422, 429, 503)
    },
)


@router.post("/auth/team", response_model=game.Session)
def login_team(body: game.TeamLogin): ...


@router.post("/auth/organiser", response_model=game.Session)
def login_organiser(body: game.OrganiserLogin): ...


@router.delete("/auth/session", status_code=204)
def logout(): ...


@router.get("/state", response_model=game.TeamState)
def state(): ...


@router.post("/puzzles/{puzzle_id}/submissions", response_model=game.SubmissionResult)
def submit(puzzle_id: game.PuzzleId, body: game.Submission): ...


@router.post("/puzzles/{puzzle_id}/start", response_model=game.TeamState)
def start(puzzle_id: game.PuzzleId, body: game.Mutation): ...


@router.post("/puzzles/{puzzle_id}/hints", response_model=game.AssistanceResult)
def hint(puzzle_id: game.PuzzleId, body: game.Mutation): ...


@router.post("/puzzles/{puzzle_id}/assistance", response_model=game.AssistanceResult)
def assist(puzzle_id: game.PuzzleId, body: game.Mutation): ...


@router.post("/decisions", response_model=game.TeamState)
def decide(body: game.DecisionRequest): ...


@router.get("/evidence/assets/{asset_id}/grant", response_model=game.AssetGrant)
def grant(asset_id: str): ...


@router.get(
    "/evidence/assets/{asset_id}/content/{capability}",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            }
        }
    },
)
def deliver_asset(asset_id: str, capability: str): ...


@router.get("/leaderboard", response_model=game.Leaderboard)
def leaderboard(): ...


@router.get("/organiser/state", response_model=game.OrganiserState)
def organiser_state(): ...


@router.post("/organiser/actions", response_model=game.OrganiserResult)
def organiser_action(body: game.OrganiserCommand): ...


@router.get(
    "/stream/{audience}",
    responses={
        200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
    },
    response_class=Response,
)
def stream(audience: Literal["team", "board", "admin"]): ...


app = FastAPI(title="Reality Shift planned API", version="1.0.0")
app.include_router(router)
schema = app.openapi()
schema["components"]["schemas"]["StreamEvent"] = game.StreamEvent.model_json_schema()
schema["components"]["securitySchemes"] = {
    "Bearer": {"type": "http", "scheme": "bearer"}
}
schema["security"] = [{"Bearer": []}]
for path in ("/api/v1/auth/team", "/api/v1/auth/organiser"):
    schema["paths"][path]["post"]["security"] = []
for operations in schema["paths"].values():
    if "post" in operations:
        for status, description in (
            ("408", "Request body timed out"),
            ("413", "Request body is too large"),
        ):
            operations["post"]["responses"][status] = {
                "description": description,
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/ErrorResponse"}
                    }
                },
            }
destination = Path(__file__).resolve().parents[1] / "docs" / "openapi-v1.json"
destination.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
