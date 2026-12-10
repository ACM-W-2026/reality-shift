"""Pure Deep Dive scoring and answer matching rules.

Content remains private; callers supply the canonical answers and aliases for
one question. Ambiguous approximate matches are deliberately left for review.
"""

import re
import unicodedata
from difflib import SequenceMatcher

RARITY_POINTS = (1, 3, 6, 10, 15)


def round_score(depth: int) -> int:
    """Convert raw depth with integer half-up rounding, capped at 18."""
    if type(depth) is not int or depth < 0:
        raise ValueError("Depth must be a non-negative integer")
    return min(18, (9 * depth + 10) // 20)


def depth_label(depth: int) -> str:
    if type(depth) is not int or depth < 0:
        raise ValueError("Depth must be a non-negative integer")
    if depth < 8:
        return "Surface"
    if depth < 20:
        return "Reef"
    if depth < 36:
        return "Trench"
    return "Abyss"


def normalize_answer(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    # Treat punctuation and whitespace as equivalent boundaries before removing
    # articles; joining afterward also accepts omitted hyphens and apostrophes.
    value = re.sub(r"[^\w\s]", " ", value)
    words = value.split()
    return "".join(word for word in words if word not in {"a", "an", "the"})


def match_answer(value: str, answers: dict[str, list[str]]) -> str | None:
    """Return a canonical ID only for an unambiguous match.

    Exact and explicit alias matches take precedence over conservative spelling
    similarity. Collisions never produce an arbitrary answer.
    """
    query = normalize_answer(value)
    if not query:
        return None
    normalized = {
        canonical: {normalize_answer(item) for item in [canonical, *aliases]}
        for canonical, aliases in answers.items()
    }
    exact = {canonical for canonical, names in normalized.items() if query in names}
    if len(exact) == 1:
        return next(iter(exact))
    if exact or len(query) < 6:
        return None
    matches = {
        canonical
        for canonical, names in normalized.items()
        if any(
            len(name) >= 6
            and abs(len(query) - len(name)) <= 2
            and SequenceMatcher(None, query, name, autojunk=False).ratio() >= 0.88
            for name in names
        )
    }
    return next(iter(matches)) if len(matches) == 1 else None
