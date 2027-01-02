"""Store credentials in the operating system credential vault."""

from hashlib import sha256
from urllib.parse import urlsplit

import keyring

from public.config.model_config import ProviderConfig

SERVICE = "LightTrace"


def key_preview(
    secret: str | None,
) -> str:
    """Mask a saved key for display in provider settings.

    Args:
        secret (str | None): Credential from the operating system vault.

    Returns:
        str: Empty for missing keys, fully masked for short keys, or a preview.
    """
    if not secret:
        return ""
    if len(secret) < 12:
        return "••••••••"
    return f"{secret[:3]}••••••••{secret[-4:]}"


def credential_id(
    provider: ProviderConfig,
) -> str:
    """Identify a credential by its provider, protocol and API endpoint.

    Args:
        provider (ProviderConfig): Saved provider settings.

    Returns:
        str: Stable vault account name for this endpoint.
    """
    endpoint = f"{provider.protocol}:{provider.host.rstrip('/')}"
    return f"{provider.id}:{sha256(endpoint.encode()).hexdigest()}"


def get_secret(
    provider: ProviderConfig,
) -> str | None:
    """Read a provider credential.

    Args:
        provider (ProviderConfig): Saved provider settings.

    Returns:
        str | None: Credential, or None when absent.
    """
    return keyring.get_password(SERVICE, credential_id(provider))


def validate_secret_endpoint(
    provider: ProviderConfig,
) -> None:
    """Check the destination before sending or storing a credential.

    Args:
        provider (ProviderConfig): Saved provider settings.

    Returns:
        None: The endpoint uses HTTPS or a local address.
    """
    url = urlsplit(provider.host)
    if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use HTTPS for remote API keys.")


def set_secret(
    provider: ProviderConfig,
    secret: str,
) -> None:
    """Save or remove a provider credential.

    Args:
        provider (ProviderConfig): Saved provider settings.
        secret (str): API key; empty string removes the credential.

    Returns:
        None: Credential vault is updated.
    """
    if secret:
        validate_secret_endpoint(provider)
        keyring.set_password(SERVICE, credential_id(provider), secret)
    elif get_secret(provider):
        keyring.delete_password(SERVICE, credential_id(provider))


def service_account(
    service: str,
) -> str:
    """Name a credential that belongs to a service instead of a model provider.

    Args:
        service (str): Service name such as "serpapi".

    Returns:
        str: Vault account name for the service.
    """
    return f"service:{service}"


def get_service_secret(
    service: str,
) -> str | None:
    """Read a service credential.

    Args:
        service (str): Service name such as "serpapi".

    Returns:
        str | None: Credential, or None when absent.
    """
    return keyring.get_password(SERVICE, service_account(service))


def set_service_secret(
    service: str,
    secret: str,
) -> None:
    """Save or remove a service credential.

    Args:
        service (str): Service name such as "serpapi".
        secret (str): Credential; empty string removes it.

    Returns:
        None: Credential vault is updated.
    """
    if secret:
        keyring.set_password(SERVICE, service_account(service), secret)
    elif get_service_secret(service):
        keyring.delete_password(SERVICE, service_account(service))
