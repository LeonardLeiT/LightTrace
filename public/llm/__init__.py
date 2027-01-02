"""Agent-facing model helpers.

Submodules load on first attribute access so that the web API can use the
HTTP transport in client.py and capabilities.py without importing the helpers.
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .default_chat import ask_default_model
    from .image_to_text import describe_image
    from .model_registry import ModelInfo, ModelType, available_models, discover_models
    from .resolver import resolve_model
    from .text_to_image import generate_image
    from .text_to_text import generate_text

_EXPORTS = {
    "ModelInfo": "model_registry",
    "ModelType": "model_registry",
    "ask_default_model": "default_chat",
    "available_models": "model_registry",
    "describe_image": "image_to_text",
    "discover_models": "model_registry",
    "resolve_model": "resolver",
    "generate_image": "text_to_image",
    "generate_text": "text_to_text",
}
__all__ = sorted(_EXPORTS)


def __getattr__(
    name: str,
) -> Any:
    """Import the submodule that defines the requested attribute.

    Args:
        name (str): Exported class or function name.

    Returns:
        Any: Attribute from the defining submodule.

    Raises:
        AttributeError: If the package does not export the name.
    """
    if name in _EXPORTS:
        return getattr(import_module(f".{_EXPORTS[name]}", __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    """List lazy exports next to the module's own attributes.

    Returns:
        list[str]: Sorted attribute names.
    """
    return sorted(set(globals()) | set(_EXPORTS))
