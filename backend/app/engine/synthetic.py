"""Public arithmetic fixtures for engine rehearsal only."""

from pydantic import StrictInt

from app.engine.catalog import PUZZLES
from app.engine.evaluator import Context, Evaluation, Projection, Step
from app.schemas.game import Input


class Question(Input):
    operands: tuple[StrictInt, StrictInt]


class Key(Input):
    answer: StrictInt


class SyntheticEvaluator:
    def validate_content(self, public, private):
        operands = Question.model_validate(public).operands
        if Key.model_validate(private).answer != sum(operands):
            raise ValueError("Inconsistent synthetic arithmetic fixture")

    def start(self, context: Context):
        return Step("sum")

    def project(self, context: Context, step_id: str):
        return Projection(
            "Enter the sum of the two operands.",
            {
                "operands": context.public["operands"],
                "history": list(context.history),
                "rehearsal": True,
            },
        )

    def answer_model(self, step_id: str):
        return Key

    def evaluate(self, context: Context, step_id: str, answer: Key):
        cap = PUZZLES[context.puzzle_id].cap
        target = context.private["answer"]
        first = cap // 2
        components = {"method": first}
        if answer.answer == target:
            report_state = {
                "deep-dive": {"depth": 12},
                "evidence-seal": {"accusation_correct": True},
            }.get(context.puzzle_id)
            return Evaluation(
                "pass",
                {"message": "Accepted"},
                components | {"result": cap - first},
                solved=True,
                state=report_state,
            )
        if abs(answer.answer - target) == 1:
            return Evaluation("partial", {"message": "Partial credit"}, components)
        return Evaluation("fail", {"message": "Try again"})
