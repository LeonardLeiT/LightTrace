"""Short-lived, process-local credentials for the model selection dialog."""

import asyncio
from dataclasses import dataclass, field
from secrets import token_urlsafe
from time import monotonic

from fastapi import HTTPException

from public.config.model_config import ProviderConfig

TTL_SECONDS = 900


@dataclass
class Replacement:
    provider: ProviderConfig
    secret: str = field(repr=False)
    catalog_ids: set[str]
    expires: float
    verified: set[tuple[str, str]] = field(default_factory=set)


_pending: dict[str, Replacement] = {}


def create_replacement(
    provider: ProviderConfig,
    secret: str,
    model_ids: list[str],
) -> str:
    """Hold a candidate key while the user chooses models.

    Args:
        provider (ProviderConfig): Original saved provider.
        secret (str): Candidate key.
        model_ids (list[str]): IDs returned by this key.

    Returns:
        str: Temporary verification ID.
    """
    for existing, pending in list(_pending.items()):
        if pending.provider.id == provider.id:
            discard_replacement(existing)
    token = token_urlsafe(32)
    _pending[token] = Replacement(provider, secret, set(model_ids), monotonic() + TTL_SECONDS)
    asyncio.get_running_loop().call_later(TTL_SECONDS, discard_replacement, token)
    return token


def get_replacement(
    token: str,
    provider_id: str | None = None,
) -> Replacement:
    """Resolve a live verification session for its original provider.

    Args:
        token (str): Temporary verification ID.
        provider_id (str | None): Expected provider for a model check.

    Returns:
        Replacement: Pending credential and verification results.
    """
    pending = _pending.get(token)
    if not pending or pending.expires <= monotonic() or (provider_id and pending.provider.id != provider_id):
        raise HTTPException(409, "Key verification expired. Enter the key again.")
    return pending


def discard_replacement(
    token: str,
) -> None:
    """Forget the candidate key on cancellation, expiry or completion.

    Args:
        token (str): Temporary verification ID.
    """
    _pending.pop(token, None)
