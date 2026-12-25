"""Serves the built website, for hosts where the API and the website share one container."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles

from app.core.errors import not_found


class Assets(StaticFiles):
    """File names here contain a hash of the content, so they never change."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def install(app: FastAPI, folder: Path) -> None:
    app.mount("/assets", Assets(directory=folder / "assets"))

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon():
        return FileResponse(folder / "favicon.svg")

    # Added last: every address that is not the API's is a page of the website.
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def page(path: str):
        if path == "api" or path.startswith("api/"):
            raise not_found()
        return FileResponse(folder / "index.html", headers={"Cache-Control": "no-cache"})
