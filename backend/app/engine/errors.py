class GameError(Exception):
    def __init__(self, status: int, code: str, message: str, headers=None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers


def unauthorized():
    return GameError(
        401,
        "unauthenticated",
        "Authentication required.",
        {"WWW-Authenticate": "Bearer"},
    )


def forbidden():
    return GameError(403, "forbidden", "Access denied.")


def missing():
    return GameError(404, "not_found", "Resource not found.")


def unavailable():
    return GameError(503, "game_unavailable", "Game is temporarily unavailable.")


def conflict(code: str, message: str):
    return GameError(409, code, message)


def invalid_answer():
    return GameError(
        422, "invalid_answer", "Answer does not match the current puzzle step."
    )
