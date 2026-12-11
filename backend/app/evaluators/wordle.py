"""Round 1 access codeword."""

import re
from collections import Counter

from pydantic import field_validator

from app.engine.errors import conflict
from app.engine.evaluator import Context, Evaluation, Projection, Step
from app.schemas.game import Input

MAX_GUESSES = 6
BONUSES = (4, 4, 3, 2, 1, 0)
HINT_THRESHOLDS = (3, 5)


def codeword(value: str) -> str:
    return value.strip().upper().replace("’", "").replace("'", "")


class Guess(Input):
    guess: str

    @field_validator("guess")
    @classmethod
    def five_letters(cls, value):
        if not re.fullmatch(r"[A-Za-z]{5}", value.strip()):
            raise ValueError("Use five letters")
        return value.strip().upper()


def tiles(guess: str, target: str) -> list[str]:
    marks = ["absent"] * len(target)
    remaining = Counter()
    for index, (letter, expected) in enumerate(zip(guess, target, strict=True)):
        if letter == expected:
            marks[index] = "correct"
        else:
            remaining[expected] += 1
    for index, letter in enumerate(guess):
        if marks[index] != "correct" and remaining[letter]:
            marks[index] = "present"
            remaining[letter] -= 1
    return marks


class Wordle:
    def validate_content(self, public, private):
        target = codeword(private["answer"])
        if not re.fullmatch(r"[A-Z]{5}", target):
            raise ValueError("Wordle requires a five-letter codeword")
        if (
            not isinstance(public["starting_clue"], str)
            or not public["starting_clue"].strip()
        ):
            raise ValueError("Wordle requires a starting clue")

    def recover_state(self, context, fallback, *, timed_out):
        return {**fallback, "codeword": codeword(context.private["answer"])}

    def start(self, context: Context):
        return Step("guess", {"guesses": []})

    def hint_unlocked(self, context: Context, index: int) -> bool:
        """Zero-based index into the paid manifest hint list."""
        return 0 <= index < len(HINT_THRESHOLDS) and (
            len(context.step_state.get("guesses", [])) >= HINT_THRESHOLDS[index]
        )

    def is_exhausted(self, context: Context) -> bool:
        return len(context.step_state.get("guesses", [])) >= MAX_GUESSES

    def project(self, context: Context, step_id: str):
        return Projection(
            "Decrypt the five-letter access codeword in six guesses.",
            {
                "starting_clue": context.public["starting_clue"],
                "guesses": context.step_state.get("guesses", []),
                "hint_thresholds": list(HINT_THRESHOLDS),
                "max_guesses": MAX_GUESSES,
            },
        )

    def answer_model(self, step_id: str):
        return Guess

    def evaluate(self, context: Context, step_id: str, answer: Guess):
        history = context.step_state.get("guesses", [])
        if len(history) >= MAX_GUESSES:
            raise conflict(
                "guesses_exhausted", "Use emergency assistance to recover the codeword."
            )
        target = codeword(context.private["answer"])
        marks = tiles(answer.guess, target)
        guess = {"word": answer.guess, "tiles": marks}
        state = {"guesses": [*history, guess]}
        if answer.guess == target:
            bonus = BONUSES[len(history)]
            components = {"solve": 12}
            if bonus:
                components["speed_bonus"] = bonus
            return Evaluation(
                "pass",
                {"message": "Access codeword recovered."},
                components,
                solved=True,
                state=state | {"codeword": target},
            )
        message = (
            "Use emergency assistance to continue."
            if len(state["guesses"]) == MAX_GUESSES
            else "Try another codeword."
        )
        return Evaluation("fail", {"message": message, "tiles": marks}, state=state)


evaluator = Wordle()
