"""Protocol encoders that turn normalized messages into provider requests."""

from .anthropic import Anthropic
from .gemini import Gemini
from .openai import OpenAI

PROTOCOLS = {"openai": OpenAI(), "anthropic": Anthropic(), "gemini": Gemini()}

__all__ = ["Anthropic", "Gemini", "OpenAI", "PROTOCOLS"]
