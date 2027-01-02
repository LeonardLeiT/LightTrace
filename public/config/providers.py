"""Read the built-in model providers and apply their connection definitions."""

from pydantic import BaseModel, ConfigDict, model_validator

from public.config.model_config import ProviderDefinition, WorkspaceConfig
from public.config.paths import WORKSPACE


class ProviderRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    providers: list[ProviderDefinition]

    @model_validator(mode="after")
    def validate_ids(
        self,
    ) -> "ProviderRegistry":
        """Keep built-in IDs unique and distinct from user-created providers."""
        ids = [provider.id for provider in self.providers]
        if len(ids) != len(set(ids)) or any(key.startswith("custom-") for key in ids):
            raise ValueError("Built-in provider IDs must be unique and cannot start with custom-")
        return self


def load_provider_definitions(
) -> dict[str, ProviderDefinition]:
    """Read the built-in provider registry in display order.

    Returns:
        dict[str, ProviderDefinition]: Definitions keyed by provider ID.
    """
    path = WORKSPACE / "registry" / "providers.json"
    registry = ProviderRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    return {item.id: item for item in registry.providers}


def apply_provider_definitions(
    config: WorkspaceConfig,
) -> None:
    """Refresh built-in metadata while preserving user-selected endpoints and models.

    Args:
        config (WorkspaceConfig): Saved or submitted configuration.

    Returns:
        None: Updates the configuration in place.
    """
    definitions = load_provider_definitions()
    for provider in config.providers:
        definition = definitions.get(provider.id)
        if definition:
            provider.name = definition.name
            provider.url = definition.url
            provider.protocol = definition.protocol
            provider.reasoning_style = definition.reasoning_style
