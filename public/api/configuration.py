"""Workspace settings and credential management."""

from threading import RLock

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, Field

from public.config.model_config import ProviderConfig, WorkspaceConfig
from public.config.providers import apply_provider_definitions, load_provider_definitions
from public.config.secrets import get_secret, key_preview, set_secret, validate_secret_endpoint
from public.storage.config import load_config, save_config
from public.llm.capabilities import model_catalog
from .models import send_request
from .replacements import create_replacement, discard_replacement, get_replacement

router = APIRouter()
write_lock = RLock()


class SecretInput(BaseModel):
    secret: str = Field(max_length=8192)
    host: str = Field(min_length=1)
    include_models: bool = False
    replacement: bool = False


@router.get("/api/setup")
def get_setup(
) -> dict:
    """Read public settings and credential availability.

    Returns:
        dict: Settings plus credential presence, without raw keys.
    """
    settings = load_config()
    definitions = load_provider_definitions()
    config = settings.model_dump()
    config["builtins"] = [item.model_dump() for item in definitions.values()]
    for provider, public in zip(settings.providers, config["providers"]):
        try:
            public["keyPreview"] = key_preview(get_secret(provider))
        except Exception:
            public["keyPreview"] = ""
        public["hasKey"] = bool(public["keyPreview"])
    return config


@router.put("/api/model-configs")
def update_config(
    config: WorkspaceConfig,
    replacement: str | None = Header(default=None, alias="X-Model-Replacement"),
) -> dict:
    """Persist validated provider and model settings.

    Args:
        config (WorkspaceConfig): Complete public workspace settings.
        replacement (str | None): Temporary credential verification ID.

    Returns:
        dict: Save acknowledgment and key presence for changed endpoints.
    """
    with write_lock:
        apply_provider_definitions(config)
        previous = {p.id: p for p in load_config().providers}
        replaced_id = None
        retained = {p.id for p in config.providers}
        removed = [p for p in previous.values() if p.id.startswith("custom-") and p.id not in retained]
        if removed:
            if replacement:
                raise HTTPException(409, "Finish key replacement before deleting a provider.")
            remove_providers(config, removed)
        elif replacement:
            replaced_id = commit_replacement(replacement, config, previous)
        else:
            save_config(config)
    changed = {}
    for provider in config.providers:
        old = previous.get(provider.id)
        if old and provider.id != replaced_id and (old.host, old.protocol) == (provider.host, provider.protocol):
            continue
        try:
            changed[provider.id] = key_preview(get_secret(provider))
        except Exception:
            changed[provider.id] = ""
    return {"saved": True, "hasKey": {k: bool(v) for k, v in changed.items()}, "keyPreview": changed}


def remove_providers(
    config: WorkspaceConfig,
    removed: list[ProviderConfig],
) -> None:
    """Remove custom providers and their current endpoint credentials.

    Args:
        config (WorkspaceConfig): Validated settings after removal.
        removed (list[ProviderConfig]): Previously saved custom providers.

    Returns:
        None: Settings and credentials are updated together.
    """
    deleted = []
    try:
        for provider in removed:
            secret = get_secret(provider)
            if secret:
                set_secret(provider, "")
                deleted.append((provider, secret))
        save_config(config)
    except Exception:
        try:
            for provider, secret in deleted:
                set_secret(provider, secret)
        except Exception:
            raise HTTPException(503, "Could not restore the provider credential.") from None
        raise HTTPException(503, "Could not delete the provider. Check the credential vault and storage.") from None


@router.put("/api/model-configs/{provider_id}/secret")
async def update_secret(
    provider_id: str,
    body: SecretInput,
) -> dict:
    """Verify a key and stage replacements until model selection is complete.

    Args:
        provider_id (str): Existing provider configuration ID.
        body (SecretInput): Expected host, candidate key and model list preference.

    Returns:
        dict: Credential presence and optional verified model catalog.
    """
    provider = next((p for p in load_config().providers if p.id == provider_id), None)
    if provider is None:
        raise HTTPException(404, "Provider not found")
    if provider.host != body.host.rstrip("/"):
        raise HTTPException(409, "The API host changed. Reload the provider settings.")
    candidate = body.secret.strip()
    if body.secret and not candidate:
        raise HTTPException(422, "Enter a non-empty API key.")
    result = {"hasKey": bool(candidate)}
    if candidate:
        try:
            validate_secret_endpoint(provider)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        response = await send_request(provider, candidate)
        try:
            catalog = model_catalog(response)
        except ValueError:
            raise HTTPException(502, "Provider returned an invalid model list") from None
        if not catalog["models"]:
            raise HTTPException(422, "No models returned. The API key could not be verified.")
        if any(candidate in model_id for model_id in catalog["models"]):
            raise HTTPException(502, "Invalid model list from provider.")
        if body.include_models or body.replacement:
            result["catalog"] = catalog
        current = next((p for p in load_config().providers if p.id == provider_id), None)
        if current is None or (current.host, current.protocol) != (provider.host, provider.protocol):
            raise HTTPException(409, "The provider changed during verification. Reload the settings.")
    if body.replacement:
        if not candidate:
            raise HTTPException(422, "Enter a replacement key.")
        result["replacement"] = create_replacement(provider, candidate, catalog["models"])
        return result
    try:
        with write_lock:
            set_secret(provider, candidate)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except Exception:
        raise HTTPException(503, "OS credential vault unavailable; key was not saved") from None
    result["keyPreview"] = key_preview(candidate)
    return result


@router.delete("/api/model-configs/replacement", status_code=204)
def cancel_replacement(
    replacement: str = Header(alias="X-Model-Replacement"),
) -> None:
    """Discard an uncommitted key.

    Args:
        replacement (str): Temporary verification ID.
    """
    discard_replacement(replacement)


def commit_replacement(
    token: str,
    config: WorkspaceConfig,
    previous: dict[str, ProviderConfig],
) -> str:
    """Commit a verified model selection and restore the old key on write failure.

    Args:
        token (str): Temporary verification ID.
        config (WorkspaceConfig): Validated configuration to save.
        previous (dict[str, ProviderConfig]): Current providers by ID.

    Returns:
        str: Provider ID whose credential changed.
    """
    pending = get_replacement(token)
    provider = next((item for item in config.providers if item.id == pending.provider.id), None)
    if (not provider or previous.get(pending.provider.id) != pending.provider
            or (provider.host, provider.protocol) != (pending.provider.host, pending.provider.protocol)):
        raise HTTPException(409, "Provider changed during verification. Reload settings.")
    if not provider.models or any(
        model.id not in pending.catalog_ids
        or (model.kind != "image" and (model.id, model.kind) not in pending.verified)
        for model in provider.models
    ):
        raise HTTPException(422, "Only verified models can be saved.")
    try:
        old_key = get_secret(provider)
        set_secret(provider, pending.secret)
    except Exception:
        raise HTTPException(503, "The credential vault could not save the new key.") from None
    try:
        save_config(config)
    except Exception:
        try:
            set_secret(provider, old_key or "")
        except Exception:
            raise HTTPException(503, "Configuration save and credential restoration failed.") from None
        raise HTTPException(503, "Configuration save failed. The previous key was restored.") from None
    discard_replacement(token)
    return provider.id
