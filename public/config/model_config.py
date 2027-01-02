"""Validated public configuration shared by all agents."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator


ModelKind = Literal["chat", "embedding", "image"]


class ModelConfig(BaseModel):
    id: str = Field(min_length=1, max_length=250)
    kind: ModelKind = "chat"
    capabilities: dict[Literal["vision", "reasoning", "tools", "web", "embedding"], bool | None] = Field(default_factory=dict)
    capability_source: str = "unknown"
    # Output allowance for this model; None lets the platform choose it from the
    # capabilities, so users never have to set it.
    max_output_tokens: int | None = Field(default=None, ge=1, le=1_000_000)


class ProviderDefinition(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    name: str = Field(min_length=1, max_length=100)
    host: str
    url: str = ""
    protocol: Literal["openai", "anthropic", "gemini"] = "openai"
    # How an OpenAI-compatible service controls reasoning: "openai" sends
    # reasoning_effort, "deepseek" switches thinking on or off, "none" has no control.
    reasoning_style: Literal["openai", "deepseek", "none"] = "openai"

    @field_validator("host", "url")
    @classmethod
    def validate_url(
        cls,
        value: str,
    ) -> str:
        """Validate a provider URL.

        Args:
            value (str): Provider endpoint or documentation URL.

        Returns:
            str: Validated URL without trailing slash.
        """
        if not value:
            return value
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Use an HTTP(S) URL without credentials, query or fragment")
        return value.rstrip("/")


class ProviderConfig(ProviderDefinition):
    enabled: bool = False
    models: list[ModelConfig] = Field(default_factory=list, max_length=1000)


class WorkspaceConfig(BaseModel):
    version: Literal[1] = 1
    initialized: bool = False
    providers: list[ProviderConfig] = Field(default_factory=list, max_length=100)
    defaultModel: str = ""
    embeddingModel: str = ""

    @model_validator(mode="after")
    def validate_defaults(
        self,
    ) -> "WorkspaceConfig":
        """Check unique providers and selected model types.

        Returns:
            WorkspaceConfig: Validated workspace configuration.
        """
        if len({p.id for p in self.providers}) != len(self.providers):
            raise ValueError("Provider IDs must be unique")
        available = {f"{p.id}/{m.id}": m.kind for p in self.providers if p.enabled for m in p.models}
        if self.defaultModel and available.get(self.defaultModel) != "chat":
            raise ValueError("Choose an enabled chat model before completing setup")
        if self.embeddingModel and available.get(self.embeddingModel) != "embedding":
            raise ValueError("Choose an enabled embedding model")
        return self
