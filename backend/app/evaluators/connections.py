from random import SystemRandom
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    field_validator,
)

from app.engine.evaluator import Context, Evaluation, JSONObject, Projection, Step

MISTAKE_LIMIT = 4
Tile = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=120)]
GroupTiles = Annotated[list[Tile], Field(min_length=4, max_length=4)]
Tiles = TypeAdapter(Annotated[list[Tile], Field(min_length=16, max_length=16)])


class Group(BaseModel):
    id: Annotated[str, StringConstraints(strict=True, pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
    title: Tile
    tiles: GroupTiles


Groups = TypeAdapter(Annotated[list[Group], Field(min_length=4, max_length=4)])


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tiles: GroupTiles

    @field_validator("tiles")
    @classmethod
    def unique_tiles(cls, tiles: list[str]) -> list[str]:
        if len(set(tiles)) != len(tiles):
            raise ValueError("Select four distinct tiles.")
        return tiles


def groups(private: JSONObject) -> list[Group]:
    return Groups.validate_python(private.get("groups"))


def remaining(context: Context) -> list[Group]:
    solved = context.step_state["sector_ids"]
    return [group for group in groups(context.private) if group.id not in solved]


class Connections:
    counts_mistakes = True

    def validate_content(self, public: JSONObject, private: JSONObject) -> None:
        tiles = Tiles.validate_python(public.get("tiles"))
        categories = groups(private)
        membership = {tile for group in categories for tile in group.tiles}
        if len(membership) != 16 or membership != set(tiles):
            raise ValueError("Connections groups must partition all sixteen tiles.")
        if len({group.id for group in categories}) != 4:
            raise ValueError("Connections requires four distinct sector IDs.")

    def start(self, context: Context) -> Step:
        tiles = Tiles.validate_python(context.public.get("tiles"))
        SystemRandom().shuffle(tiles)
        return Step(
            "group",
            {
                "tile_order": tiles,
                "sector_ids": [],
                "mistakes": 0,
                "misses": [],
            },
        )

    def project(self, context: Context, step_id: str) -> Projection:
        state = context.step_state
        categories = {group.id: group for group in groups(context.private)}
        solved = [categories[group_id] for group_id in state["sector_ids"]]
        claimed = {tile for group in solved for tile in group.tiles}
        return Projection(
            "Select four related tiles to recover an archive sector.",
            {
                "tiles": [tile for tile in state["tile_order"] if tile not in claimed],
                "solved_groups": [
                    {"title": group.title, "tiles": group.tiles} for group in solved
                ],
                "mistakes_remaining": MISTAKE_LIMIT - state["mistakes"],
                "feedback": state.get("feedback"),
            },
        )

    def answer_model(self, step_id: str) -> type[BaseModel]:
        return Selection

    def is_exhausted(self, context: Context) -> bool:
        return context.step_state["mistakes"] >= MISTAKE_LIMIT

    def reveal_hint(self, context: Context, index: int) -> str:
        candidates = remaining(context)
        if index == 0:
            return f"Unsolved category: {candidates[0].title}"
        if index == 1:
            available = {tile for group in candidates for tile in group.tiles}
            tile = next(
                tile for tile in context.step_state["tile_order"] if tile in available
            )
            return f"Tile in an unsolved category: {tile}"
        raise ValueError("Connections has two hints.")

    def evaluate(self, context: Context, step_id: str, answer: Selection) -> Evaluation:
        state = context.step_state
        if len(state["sector_ids"]) == 4:
            return Evaluation("fail", {"message": "Archive sectors already recovered."})
        if self.is_exhausted(context):
            return Evaluation(
                "fail",
                {
                    "message": "No mistakes remain. Request assistance to recover the archive."
                },
            )

        selection = set(answer.tiles)
        unsolved = remaining(context)
        available = {tile for group in unsolved for tile in group.tiles}
        if not selection <= available:
            return Evaluation("fail", {"message": "Select four available tiles."})

        for group in unsolved:
            if selection == set(group.tiles):
                sectors = [*state["sector_ids"], group.id]
                components = {f"sector:{group.id}": 3}
                if len(sectors) == 4:
                    components["completion"] = MISTAKE_LIMIT - state["mistakes"]
                    return Evaluation(
                        "pass",
                        {"message": "Archive sectors recovered."},
                        components,
                        solved=True,
                        state={"sector_ids": sectors},
                    )
                feedback = {"message": f"Sector recovered: {group.title}"}
                return Evaluation(
                    "partial",
                    feedback,
                    components,
                    state={**state, "sector_ids": sectors, "feedback": feedback},
                )

        ordered = sorted(selection)
        if ordered in state["misses"]:
            return Evaluation(
                "fail", {"message": "That combination has already been submitted."}
            )

        mistakes = state["mistakes"] + 1
        one_away = any(
            len(selection.intersection(group.tiles)) == 3 for group in unsolved
        )
        message = "One away." if one_away else "No matching sector."
        if mistakes == MISTAKE_LIMIT:
            message += " No mistakes remain. Request assistance to recover the archive."
        feedback = {"message": message, "one_away": one_away}
        return Evaluation(
            "fail",
            feedback,
            state={
                **state,
                "mistakes": mistakes,
                "misses": [*state["misses"], ordered],
                "feedback": feedback,
            },
        )


evaluator = Connections()
