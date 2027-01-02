"""Text input to text output."""

from public.config.secrets import get_secret
from .client import assistant_text, request_provider_sync
from .resolver import resolve_model


def generate_text(
    provider: str,
    model_name: str,
    prompt: str,
    *,
    temperature: float | None = 0.2,
    max_tokens: int | None = 4096,
    timeout: float = 120,
    max_retries: int = 3,
) -> str:
    """
    Generate text from a text prompt.

    Args:
        provider (str): Provider ID from LightTrace Configuration.
        model_name (str): Model identifier for this request.
        prompt (str): Text prompt.
        temperature (float | None): Sampling temperature; None uses the provider default.
        max_tokens (int | None): Maximum output tokens; None uses the provider default.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of transport retries.

    Returns:
        str: Assistant text.

    Raises:
        ValueError: If the inputs are invalid or the chat model is unavailable.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("model_name must be a non-empty string")
    if temperature is not None and not 0 <= temperature <= 2:
        raise ValueError("temperature must be between 0 and 2")
    if (max_tokens is not None and max_tokens <= 0) or timeout <= 0 or max_retries < 0:
        raise ValueError("Invalid token limit, timeout or retry count")
    entry, model = resolve_model(f"{provider}/{model_name.strip()}")
    result = request_provider_sync(
        entry, get_secret(entry) or "", model_name=model.id, prompt=prompt.strip(),
        temperature=temperature, max_tokens=max_tokens, timeout=timeout, max_retries=max_retries,
    )
    return assistant_text(entry.protocol, result)
