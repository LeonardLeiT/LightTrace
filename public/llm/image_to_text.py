"""Image and text input to text output."""

import base64
from pathlib import Path

from public.config.secrets import get_secret
from public.files.detect import sniff
from .client import assistant_text, request_provider_sync
from .resolver import resolve_model


def describe_image(
    provider: str,
    model_name: str,
    image_path: str | Path,
    prompt: str,
    *,
    temperature: float | None = 0.2,
    max_tokens: int | None = 4096,
    timeout: float = 120,
    max_retries: int = 3,
) -> str:
    """
    Send a local image and prompt to a vision-capable chat model.

    Args:
        provider (str): Provider ID from LightTrace Configuration.
        model_name (str): Vision-capable model identifier for this request.
        image_path (str | Path): Path to a JPEG, PNG, GIF, or WebP image.
        prompt (str): Question or instruction about the image.
        temperature (float | None): Sampling temperature; None uses the provider default.
        max_tokens (int | None): Maximum output tokens; None uses the provider default.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of transport retries.

    Returns:
        str: Assistant text.

    Raises:
        ValueError: If the prompt, model or image format is invalid.
        FileNotFoundError: If the image does not exist.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("model_name must be a non-empty string")
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(path)
    data = path.read_bytes()
    detected = sniff(data)
    if not detected or detected[0] != "image":
        raise ValueError("image must be JPEG, PNG, GIF, or WebP")
    mime_type = detected[1]
    encoded = base64.b64encode(data).decode("ascii")
    entry, model = resolve_model(f"{provider}/{model_name.strip()}", needs_vision=True)
    result = request_provider_sync(
        entry, get_secret(entry) or "", model_name=model.id, prompt=prompt.strip(),
        temperature=temperature, max_tokens=max_tokens, timeout=timeout, max_retries=max_retries,
        image=(mime_type, encoded),
    )
    return assistant_text(entry.protocol, result)
