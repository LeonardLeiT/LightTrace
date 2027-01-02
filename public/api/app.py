"""Serve LightTrace pages and local API from one FastAPI application."""

from typing import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response

from . import agents, attachments, chats, configuration, messages, models, projects, web, web_search, workspace

app = FastAPI(title="LightTrace", docs_url="/api/docs", redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.include_router(agents.router)
app.include_router(attachments.router)
app.include_router(configuration.router)
app.include_router(models.router)
app.include_router(projects.router)
app.include_router(chats.router)
app.include_router(messages.router)
app.include_router(web_search.router)
app.include_router(workspace.router)
web.mount_web(app)


@app.middleware("http")
async def protect_local_api(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Reject cross-origin API access to local configuration.

    Args:
        request (Request): Incoming browser request.
        call_next (Callable): Next middleware handler.

    Returns:
        Response: API response or rejected origin response.
    """
    if request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if request.headers.get("sec-fetch-site") == "cross-site" or (origin and urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"detail": "Cross-origin API requests are not permitted"}, status_code=403)
    return await call_next(request)
