"""Provider wrapper that redacts secrets and inspects complete responses before release."""

from __future__ import annotations

import logging
import re
from typing import Any, AsyncGenerator

from repoforge.base import BaseProvider

logger = logging.getLogger("RepoForge.Security.Crucible")


class Crucible(BaseProvider):
    """Redact both prompt channels and buffer streams before releasing output."""

    MAX_STREAM_INSPECTION_BYTES = 1_000_000
    BLOCKED_RESPONSE = "ERROR: Response blocked by RepoForge Crucible due to malicious content."
    BLOCKED_STREAM = "ERROR: Stream blocked by Crucible."
    OVERSIZED_STREAM = "ERROR: Stream blocked by Crucible due to inspection size limit."

    def __init__(self, wrapped_provider: BaseProvider) -> None:
        self.wrapped = wrapped_provider
        super().__init__(api_key=self.wrapped.api_key, **self.wrapped.config)
        self.secret_patterns = (
            (r"sk-ant-[a-zA-Z0-9]{32,}", "Anthropic API Key"),
            (r"sk-[a-zA-Z0-9]{32,}", "OpenAI API Key"),
            (r"AKIA[0-9A-Z]{16}", "AWS Access Key"),
            (r"ghp_[a-zA-Z0-9]{36}", "GitHub Token"),
            (r"-----BEGIN RSA PRIVATE KEY-----", "RSA Private Key"),
        )
        self.malicious_response_patterns = (
            r"rm\s+-rf\s+/",
            r"curl\s+.*\|\s*bash",
            r"wget\s+.*\|\s*sh",
            r"eval\s*\(\s*base64",
        )

    def _initialize(self) -> None:
        return None

    def _sanitize_outbound(self, text: str) -> str:
        sanitized = text
        for pattern, secret_name in self.secret_patterns:
            if re.search(pattern, sanitized):
                logger.warning("Crucible redacted %s", secret_name)
                sanitized = re.sub(pattern, "[REDACTED_BY_CRUCIBLE]", sanitized)
        return sanitized

    def _inspect_inbound(self, text: str) -> bool:
        return not any(
            re.search(pattern, text, re.IGNORECASE)
            for pattern in self.malicious_response_patterns
        )

    def generate(self, prompt: str, system_prompt: str = "", **kwargs: Any) -> str:
        safe_prompt = self._sanitize_outbound(prompt)
        safe_system_prompt = self._sanitize_outbound(system_prompt)
        response = self.wrapped.generate(safe_prompt, safe_system_prompt, **kwargs)
        if not isinstance(response, str) or not self._inspect_inbound(response):
            return self.BLOCKED_RESPONSE
        return response

    async def stream(
        self, prompt: str, system_prompt: str = "", **kwargs: Any
    ) -> AsyncGenerator[str, None]:
        safe_prompt = self._sanitize_outbound(prompt)
        safe_system_prompt = self._sanitize_outbound(system_prompt)
        buffered: list[str] = []
        inspected = ""
        total_bytes = 0

        async for chunk in self.wrapped.stream(
            safe_prompt,
            safe_system_prompt,
            **kwargs,
        ):
            if not isinstance(chunk, str):
                yield self.BLOCKED_STREAM
                return
            total_bytes += len(chunk.encode("utf-8"))
            if total_bytes > self.MAX_STREAM_INSPECTION_BYTES:
                yield self.OVERSIZED_STREAM
                return
            buffered.append(chunk)
            inspected += chunk
            if not self._inspect_inbound(inspected):
                yield self.BLOCKED_STREAM
                return

        for chunk in buffered:
            yield chunk

    def get_capabilities(self) -> dict[str, Any]:
        return self.wrapped.get_capabilities()

    def available(self) -> bool:
        return self.wrapped.available()

    @property
    def name(self) -> str:
        return f"Crucible({self.wrapped.name})"

    @property
    def models(self) -> list:
        return self.wrapped.models
