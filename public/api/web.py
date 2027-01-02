"""Serve the frontend entry point and static resources."""

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from public.config.paths import WEB_ROOT

router = APIRouter()
WEB_BUILD = WEB_ROOT / "dist"


@router.get("/", include_in_schema=False)
@router.get("/welcome", include_in_schema=False)
@router.get("/providers", include_in_schema=False)
@router.get("/default-models", include_in_schema=False)
@router.get("/agent-square", include_in_schema=False)
@router.get("/agents/{agent_id}", include_in_schema=False)
@router.get("/chat/{chat_id}", include_in_schema=False)
@router.get("/tasks/{task_id}", include_in_schema=False)
@router.get("/settings", include_in_schema=False)
@router.get("/settings/providers", include_in_schema=False)
@router.get("/settings/default-models", include_in_schema=False)
@router.get("/settings/web-search", include_in_schema=False)
def web_page(
) -> FileResponse:
    """Serve the frontend entry point for direct visits and reloads.

    Returns:
        FileResponse: HTML shell for the requested page.
    """
    index = WEB_BUILD / "index.html"
    if not index.is_file():
        raise HTTPException(503, "Build the frontend in workspace/web with pnpm install and pnpm build.")
    return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-cache"})


class AssetFiles(StaticFiles):
    """Serve WebP images consistently across Windows MIME configurations."""

    async def get_response(
        self,
        path: str,
        scope: Scope,
    ) -> Response:
        """Return an asset using the correct media type for WebP files.

        Args:
            path (str): Requested asset path.
            scope (Scope): Request scope.

        Returns:
            Response: The asset response.
        """
        response = await super().get_response(path, scope)
        if path.lower().endswith(".webp") and response.status_code == 200:
            response.headers["content-type"] = "image/webp"
        return response


def mount_web(
    app: FastAPI,
) -> None:
    """Register the frontend routes and asset directories.

    Args:
        app (FastAPI): LightTrace application.
    """
    app.include_router(router)
    app.mount("/assets", AssetFiles(directory=WEB_ROOT / "assets"), name="assets")
    app.mount("/bundles", StaticFiles(directory=WEB_BUILD / "bundles", check_dir=False), name="bundles")
