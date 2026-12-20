"""Serve the built React site (Task 11): one address for the site and the API in production.

Hashed files under assets/ never change, so browsers keep them for a year; index.html is
always re-checked so a deploy shows at once. Any other path that isn't a file is a
client-side route (/search, /settings ...): it gets index.html. /api/* never does.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

LONG_CACHE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"
NOT_SITE = ("api/", "assets/")  # missing files here are real 404s, not routes


def install_site(app: FastAPI, dist: Path) -> None:
    root = dist.resolve()
    index = root / "index.html"

    # Registered after the API routers, so every /api route wins.
    @app.get("/{path:path}", include_in_schema=False)
    def site(path: str) -> FileResponse:
        if path == "api" or path.startswith(NOT_SITE):
            target = (root / path).resolve()
            if path.startswith("assets/") and target.is_file() and target.is_relative_to(root):
                return FileResponse(target, headers={"Cache-Control": LONG_CACHE})
            raise StarletteHTTPException(status_code=404)
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target, headers={"Cache-Control": NO_CACHE})
        return FileResponse(index, headers={"Cache-Control": NO_CACHE})
