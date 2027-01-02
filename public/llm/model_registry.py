"""List configured models locally or explicitly discover a remote catalog."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from public.config.model_config import ModelConfig
from public.config.secrets import get_secret
from .capabilities import model_catalog
from .client import request_provider_sync
from .resolver import configured_provider


class ModelType(StrEnum):
    """Task types supported by this project's model adapters."""

    TEXT_TO_TEXT = "text-to-text"
    MULTIMODAL = "multimodal"
    IMAGE_TO_TEXT = "image-to-text"
    TEXT_TO_IMAGE = "text-to-image"
    EMBEDDING = "embedding"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ModelInfo:
    """A model ID and its explicitly declared capabilities."""

    model_id: str
    types: tuple[ModelType, ...]


def _model_types(
    model: ModelConfig,
    *,
    remote_vision: bool | None = None,
) -> tuple[ModelType, ...]:
    """Translate saved model types and vision metadata into agent capabilities."""
    if model.kind == "image":
        return (ModelType.TEXT_TO_IMAGE,)
    if model.kind == "embedding":
        return (ModelType.EMBEDDING,)
    vision = model.capabilities.get("vision")
    if vision is True or (vision is None and remote_vision is True):
        return (ModelType.TEXT_TO_TEXT, ModelType.MULTIMODAL, ModelType.IMAGE_TO_TEXT)
    return (ModelType.TEXT_TO_TEXT,)


def available_models(
    provider: str,
) -> list[ModelInfo]:
    """List saved models without reading credentials or contacting a provider.

    Args:
        provider (str): Enabled provider ID from LightTrace settings.

    Returns:
        list[ModelInfo]: Saved models in ID order.
    """
    entry = configured_provider(provider)
    return [ModelInfo(model.id, _model_types(model)) for model in sorted(entry.models, key=lambda item: item.id)]


def discover_models(
    provider: str,
) -> list[ModelInfo]:
    """Fetch the remote catalog without changing the selected models.

    Args:
        provider (str): Enabled provider ID from LightTrace settings.

    Returns:
        list[ModelInfo]: Remote model IDs and known capabilities, including unselected models.
    """
    entry = configured_provider(provider)
    catalog = model_catalog(request_provider_sync(entry, get_secret(entry) or ""))
    saved = {model.id: model for model in entry.models}
    found = {}
    for row in catalog["details"]:
        model_id = row["id"]
        model = saved.get(model_id)
        if model:
            found[model_id] = _model_types(model, remote_vision=row["capabilities"]["vision"])
        elif row["capabilities"]["embedding"]:
            found[model_id] = (ModelType.EMBEDDING,)
        elif row["capabilities"]["vision"]:
            found[model_id] = (ModelType.TEXT_TO_TEXT, ModelType.MULTIMODAL, ModelType.IMAGE_TO_TEXT)
        else:
            found[model_id] = (ModelType.UNKNOWN,)
    return [ModelInfo(model_id, found[model_id]) for model_id in catalog["models"]]
