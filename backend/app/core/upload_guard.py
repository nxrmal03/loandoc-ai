"""Turns away oversized requests before their body is read.

FastAPI parses a body before it checks who sent it, so without this anyone
could fill the disk with temporary files, or the memory with JSON.
"""
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class UploadGuard:
    def __init__(
        self, app: ASGIApp, upload_path: str, max_upload_bytes: int, max_bytes: int,
        upload_error: str,
    ) -> None:
        self._app = app
        self._upload_path = upload_path
        self._max_upload_bytes = max_upload_bytes
        self._max_bytes = max_bytes
        self._upload_error = upload_error

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in {"POST", "PUT", "PATCH"}:
            headers = dict(scope["headers"])
            length = headers.get(b"content-length", b"")
            if scope["path"] == self._upload_path:
                limit, message = self._max_upload_bytes, self._upload_error
            else:
                limit, message = self._max_bytes, "Request too large."
            error = None
            if b"transfer-encoding" in headers:
                error = JSONResponse({"detail": "Content-Length is required."}, 411)
            elif length.isdigit() and int(length) > limit:
                error = JSONResponse({"detail": message}, 413)
            if error:
                await error(scope, receive, send)
                return
        await self._app(scope, receive, send)
