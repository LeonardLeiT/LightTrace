"""Text input to image output for OpenAI-compatible image-generation endpoints."""

from public.config.secrets import get_secret
from .client import request_provider_sync
from .resolver import resolve_model


def generate_image(
    provider: str,
    model_name: str,
    prompt: str,
    *,
    timeout: float = 600,
    max_retries: int = 0,
) -> dict:
    """
    Request an image from a model supporting the OpenAI Images API.

    Args:
        provider (str): Provider ID from LightTrace Configuration.
        model_name (str): Image-generation model identifier for this request.
        prompt (str): Image description.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of transport retries.

    Returns:
        dict: Provider response whose "data" items carry a "url" or "b64_json" field.

    Raises:
        ValueError: If the prompt is empty, the image model is unavailable or the provider does not use the
            OpenAI-compatible protocol.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("model_name must be a non-empty string")
    entry, model = resolve_model(f"{provider}/{model_name.strip()}", kind="image")
    return request_provider_sync(
        entry, get_secret(entry) or "", model_name=model.id, kind="image", prompt=prompt.strip(),
        timeout=timeout, max_retries=max_retries,
    )
