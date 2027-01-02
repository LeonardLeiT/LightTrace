"""Resolve providers and callable models from the saved workspace settings."""

from public.config.model_config import ModelConfig, ModelKind, ProviderConfig, WorkspaceConfig
from public.storage.config import load_config


def configured_provider(
    provider: str,
    *,
    config: WorkspaceConfig | None = None,
) -> ProviderConfig:
    """Resolve an enabled provider by its web configuration ID.

    Args:
        provider (str): Provider ID from LightTrace Configuration.
        config (WorkspaceConfig | None): Optional existing configuration snapshot.

    Returns:
        ProviderConfig: Enabled provider settings.

    Raises:
        ValueError: If the provider is unknown or disabled.
    """
    settings = config if config is not None else load_config()
    for entry in settings.providers:
        if entry.id == provider and entry.enabled:
            return entry
    raise ValueError(f"Enable provider {provider!r} in LightTrace Configuration")


def resolve_model(
    reference: str = "",
    *,
    kind: ModelKind = "chat",
    needs_vision: bool = False,
) -> tuple[ProviderConfig, ModelConfig]:
    """Select a saved model for a workspace or agent request.

    Args:
        reference (str): Provider ID and complete model ID, separated by the first slash.
            An empty reference selects the configured chat or embedding default.
        kind (ModelKind): Required model type.
        needs_vision (bool): Whether the chat request contains images.

    Returns:
        tuple[ProviderConfig, ModelConfig]: Enabled provider and selected model.

    Raises:
        ValueError: If the model is unavailable, has the wrong type, or explicitly
            lacks vision support for an image input.
    """
    config = load_config()
    key = reference
    if not key:
        if kind == "chat" and config.initialized:
            key = config.defaultModel
        elif kind == "embedding":
            key = config.embeddingModel
        if not key:
            if kind == "chat":
                raise ValueError("Choose a default assistant model in Settings")
            raise ValueError(f"Choose an explicit {kind} model in Settings")
    provider_id, _, model_id = key.partition("/")
    provider = configured_provider(provider_id, config=config)
    model = next((item for item in provider.models if item.id == model_id and item.kind == kind), None)
    if model is None:
        raise ValueError(f"Unknown {kind} model {key!r}")
    if needs_vision and model.capabilities.get("vision") is False:
        raise ValueError(f"{model_id} cannot view images; choose a model with vision support")
    return provider, model
