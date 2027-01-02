"""Chat using the assistant model selected in LightTrace Configuration."""

from public.config.secrets import get_secret
from .client import request_provider, assistant_text
from .resolver import resolve_model


async def ask_default_model(
    prompt: str,
    *,
    timeout: float = 120,
    max_tokens: int = 4096,
) -> str:
    """Send a text prompt using the current workspace assistant settings.

    Args:
        prompt (str): User message.
        timeout (float): Request timeout in seconds.
        max_tokens (int): Maximum output token count.

    Returns:
        str: Assistant response text.
    """
    if not prompt.strip() or max_tokens <= 0 or timeout <= 0:
        raise ValueError("Provide a prompt, positive timeout and positive token limit")
    provider, model = resolve_model()
    result = await request_provider(
        provider, get_secret(provider) or "", model_name=model.id,
        prompt=prompt, timeout=timeout, max_tokens=max_tokens,
    )
    return assistant_text(provider.protocol, result)
