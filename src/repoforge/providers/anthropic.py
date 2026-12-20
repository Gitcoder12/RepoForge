"""Native Anthropic Messages API provider.

This adapter deliberately uses Anthropic's Messages API rather than pretending
that the endpoint is OpenAI-compatible. It performs one request with no retries
or implicit provider switching.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator

from repoforge.base import BaseProvider
from repoforge.providers.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderTimeoutError,
)


class AnthropicProvider(BaseProvider):
    """Explicit Anthropic Messages API adapter."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: float = 45.0,
        client: Any = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ProviderConfigurationError("Anthropic credentials are missing.")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not 1 <= timeout <= 180
        ):
            raise ValueError("timeout must be between 1 and 180 seconds")
        self._model = model.strip()
        self._injected_client = client
        super().__init__(api_key=api_key.strip(), timeout=float(timeout))

    def _initialize(self) -> None:
        if self._injected_client is not None:
            self.client = self._injected_client
            return
        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise ProviderConfigurationError(
                'Install Anthropic support with: pip install -e ".[providers]"'
            ) from exc
        self.client = Anthropic(
            api_key=self.api_key,
            timeout=self.config["timeout"],
            max_retries=0,
        )

    def generate(
        self, prompt: str, system_prompt: str = "", **kwargs: Any
    ) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if not isinstance(system_prompt, str):
            raise ValueError("system_prompt must be a string")
        model = kwargs.pop("model", self._model)
        max_tokens = kwargs.pop("max_tokens", 2048)
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 32768:
            raise ValueError("max_tokens must be an integer between 1 and 32768")
        options: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            **kwargs,
        }
        if system_prompt.strip():
            options["system"] = system_prompt
        try:
            response = self.client.messages.create(**options)
        except Exception as exc:
            name = type(exc).__name__
            status = getattr(exc, "status_code", None)
            if name in {"AuthenticationError", "PermissionDeniedError"} or status in (401, 403):
                raise ProviderAuthenticationError("Anthropic rejected the configured credentials.") from exc
            if name == "RateLimitError" or status == 429:
                raise ProviderRateLimitError("Anthropic rate limit or quota exhausted.") from exc
            if name in {"APITimeoutError", "TimeoutError"}:
                raise ProviderTimeoutError("Anthropic request timed out.") from exc
            if name in {"APIConnectionError", "ConnectionError"}:
                raise ProviderConnectionError("Could not connect to Anthropic.") from exc
            raise ProviderRequestError(f"Anthropic request failed ({name}).") from exc

        blocks = getattr(response, "content", None)
        if not isinstance(blocks, list):
            raise ProviderResponseError("Anthropic returned an invalid message envelope.")
        text = "".join(
            block.text for block in blocks
            if getattr(block, "type", None) == "text" and isinstance(getattr(block, "text", None), str)
        )
        if not text.strip():
            raise ProviderResponseError("Anthropic returned no text content.")
        return text

    async def stream(
        self, prompt: str, system_prompt: str = "", **kwargs: Any
    ) -> AsyncGenerator[str, None]:
        """Run one bounded blocking SDK request off the event loop."""
        yield await asyncio.to_thread(self.generate, prompt, system_prompt, **kwargs)

    def get_capabilities(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "models": self.models,
            "api": "anthropic-messages",
            "streaming": False,
            "timeout_seconds": self.config["timeout"],
            "automatic_retries": 0,
            "automatic_fallback": False,
        }

    @property
    def name(self) -> str:
        return "anthropic"

    @property
    def models(self) -> list[str]:
        return [self._model]
