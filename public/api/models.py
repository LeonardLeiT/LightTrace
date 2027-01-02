"""Provider discovery and model connectivity checks."""

from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from public.config.model_config import ProviderConfig
from public.config.secrets import get_secret
from public.storage.config import load_config
from public.llm.client import request_provider
from public.llm.capabilities import model_catalog
from .replacements import get_replacement

router = APIRouter()


class CheckInput(BaseModel):
    model_name: str = Field(min_length=1, max_length=250)
    kind: Literal["chat", "embedding"] = "chat"
    replacement: str | None = None


async def call_provider(
    provider_id: str,
    *,
    model_name: str | None = None,
    kind: str = "chat",
) -> dict:
    """Call the shared model adapter with a vault credential.

    Args:
        provider_id (str): Saved provider ID.
        model_name (str | None): Model to check, or None for discovery.
        kind (str): Model type for the connectivity check.

    Returns:
        dict: Provider result with sanitized transport errors.
    """
    provider = next((p for p in load_config().providers if p.id == provider_id), None)
    if provider is None:
        raise HTTPException(404, "Provider not found")
    try:
        secret = get_secret(provider) or ""
    except Exception:
        raise HTTPException(503, "OS credential vault unavailable.") from None
    return await send_request(provider, secret, model_name=model_name, kind=kind)


async def send_request(
    provider: ProviderConfig,
    secret: str,
    *,
    model_name: str | None = None,
    kind: str = "chat",
) -> dict:
    """Send a provider request with a saved or candidate credential.

    Args:
        provider (ProviderConfig): Target endpoint.
        secret (str): Credential used for this request only.
        model_name (str | None): Model ID, or None to list models.
        kind (str): Model type for the connectivity check.

    Returns:
        dict: Parsed provider response.
    """
    try:
        return await request_provider(provider, secret, model_name=model_name, kind=kind)
    except httpx.HTTPStatusError as error:
        if error.response.status_code in (401, 403):
            raise HTTPException(422, "The provider rejected the API key or denied access.") from None
        raise HTTPException(502, f"Provider returned HTTP {error.response.status_code}. Check the endpoint, credential and model access.") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "Provider request timed out") from None
    except Exception:
        raise HTTPException(502, "Provider request failed. Check endpoint, credentials and protocol.") from None


@router.post("/api/models/{provider_id}/sync")
async def sync_models(
    provider_id: str,
) -> dict:
    """Discover provider model IDs without assuming their capabilities.

    Args:
        provider_id (str): Saved provider ID.

    Returns:
        dict: Model IDs and capability metadata for model selection.
    """
    try:
        return model_catalog(await call_provider(provider_id))
    except ValueError:
        raise HTTPException(502, "Provider returned an invalid model list")


@router.post("/api/models/{provider_id}/check")
async def check_model(
    provider_id: str,
    body: CheckInput,
) -> dict:
    """Verify model connectivity with a minimal live request.

    Args:
        provider_id (str): Saved provider ID.
        body (CheckInput): Model identifier and type.

    Returns:
        dict: Successful live verification acknowledgment.
    """
    if body.replacement:
        pending = get_replacement(body.replacement, provider_id)
        if body.model_name not in pending.catalog_ids:
            raise HTTPException(422, "Model is absent from the replacement catalog.")
        await send_request(pending.provider, pending.secret, model_name=body.model_name, kind=body.kind)
        pending.verified.add((body.model_name, body.kind))
    else:
        await call_provider(provider_id, model_name=body.model_name, kind=body.kind)
    return {"verified": True, "model": body.model_name}
