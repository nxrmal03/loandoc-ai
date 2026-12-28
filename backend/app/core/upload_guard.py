"""Turns away oversized requests before their body is read.

FastAPI parses an upload before it checks who sent it, so without this anyone
could fill the disk with temporary files.
"""
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class UploadGuard:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in {"POST", "PUT", "PATCH"}:
            headers = dict(scope["headers"])
            length = headers.get(b"content-length", b"")
            error = None
            if b"transfer-encoding" in headers:
                error = JSONResponse({"detail": "Content-Length is required."}, 411)
            elif length.isdigit() and int(length) > self._max_bytes:
                error = JSONResponse({"detail": "File too large. Max 50 MB."}, 413)
            if error:
                await error(scope, receive, send)
                return
        await self._app(scope, receive, send)
