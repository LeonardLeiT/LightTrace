"""Settings and checks for web search."""

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from public.config.secrets import get_service_secret, key_preview, set_service_secret
from public.web.search import SERVICE, DuckDuckGo, Google, engines

router = APIRouter()
PROBE = "lighttrace scientific assistant"


class KeyInput(BaseModel):
    secret: str = Field(min_length=8, max_length=256)


def _status() -> dict:
    """Describe the configured search engines.

    Returns:
        dict: Engine names in trial order and whether a SerpAPI key is stored.
    """
    try:
        key = get_service_secret(SERVICE) or ""
    except Exception:
        key = ""
    return {"engines": [engine.name for engine in engines()], "google": {"hasKey": bool(key), "keyPreview": key_preview(key)}}


@router.get("/api/web-search")
def get_web_search() -> dict:
    """Read the search configuration.

    Returns:
        dict: Engine names and the presence of a SerpAPI key, without the key itself.
    """
    return _status()


@router.put("/api/web-search/google/key")
def put_google_key(
    body: KeyInput,
) -> dict:
    """Verify a SerpAPI key with one small search, then store it in the credential vault.

    Args:
        body (KeyInput): Candidate key.

    Returns:
        dict: Updated search configuration.

    Raises:
        HTTPException: If the key is rejected, SerpAPI is unreachable or the vault fails.
    """
    candidate = body.secret.strip()
    if not candidate:
        raise HTTPException(422, "Enter a SerpAPI key.")
    try:
        Google(candidate).search(PROBE, 1)
    except httpx.HTTPStatusError as error:
        if error.response.status_code in (401, 403):
            raise HTTPException(422, "SerpAPI rejected the key.") from None
        raise HTTPException(502, f"SerpAPI returned HTTP {error.response.status_code}.") from None
    except Exception:
        raise HTTPException(502, "Could not reach SerpAPI. Check the network connection.") from None
    try:
        set_service_secret(SERVICE, candidate)
    except Exception:
        raise HTTPException(503, "OS credential vault unavailable; key was not saved") from None
    return _status()


@router.delete("/api/web-search/google/key", status_code=204)
def delete_google_key() -> None:
    """Remove the stored SerpAPI key.

    Raises:
        HTTPException: If the credential vault is unavailable.
    """
    try:
        set_service_secret(SERVICE, "")
    except Exception:
        raise HTTPException(503, "OS credential vault unavailable; key was not removed") from None


@router.post("/api/web-search/test")
def test_web_search() -> dict:
    """Run one small search on every configured engine.

    Returns:
        dict: For each engine, whether it answered and how many results it returned.
    """
    results = []
    for engine in engines():
        try:
            count = len(engine.search(PROBE, 3))
            results.append({"name": engine.name, "ok": count > 0, "count": count, "error": "" if count else "No results"})
        except Exception as error:
            results.append({"name": engine.name, "ok": False, "count": 0, "error": str(error)[:200]})
    return {"results": results, "available": any(item["ok"] for item in results)}


__all__ = ["DuckDuckGo", "Google", "router"]
