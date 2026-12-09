import asyncio

from starlette.requests import ClientDisconnect, Request

from app.schemas.common import error_response


class BodyLimit:
    """Bound actual ASGI bytes before request-model parsing, including chunked uploads."""

    def __init__(self, app, max_bytes):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        lengths = request.headers.getlist("content-length")
        if lengths and (
            len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 10
        ):
            await error_response(400, "invalid_request", "Invalid content length.")(
                scope, receive, send
            )
            return
        if lengths and int(lengths[0]) > self.max_bytes:
            await self.too_large(scope, receive, send)
            return
        data = bytearray()
        overflow = False
        try:
            async with asyncio.timeout(10):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > self.max_bytes:
                        overflow = True
                        break
                    data.extend(chunk)
        except ClientDisconnect:
            return
        except TimeoutError:
            response = error_response(408, "request_timeout", "Request body timed out.")
            await response(scope, receive, send)
            return
        if overflow:
            await self.too_large(scope, receive, send)
            return
        delivered = False

        async def read():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(data), "more_body": False}

        await self.app(scope, read, send)

    async def too_large(self, scope, receive, send):
        response = error_response(
            413, "request_too_large", "Request body is too large."
        )
        await response(scope, receive, send)
