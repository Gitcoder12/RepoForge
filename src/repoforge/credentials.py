"""Secure provider credential storage backed by the operating-system keyring.

Secrets are never written to repository files, JSON configuration, or logs.
Install the optional vault extra to enable this feature.
"""

from __future__ import annotations

from typing import Any

import re


_PROVIDER_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SERVICE_NAME = "repoforge"


class CredentialStoreError(RuntimeError):
    """Raised when a secure OS credential backend is unavailable or unusable."""


class CredentialStore:
    """Store provider API keys in a secure OS keyring, never in plaintext files."""

    def __init__(self, keyring_module: Any | None = None) -> None:
        if keyring_module is None:
            try:
                import keyring as keyring_module
            except ImportError as exc:
                raise CredentialStoreError(
                    'Secure credential storage is optional. Install with '
                    'pip install -e ".[vault]".'
                ) from exc
        self._keyring = keyring_module
        try:
            backend = self._keyring.get_keyring()
            if float(getattr(backend, "priority", 0)) <= 0:
                raise CredentialStoreError(
                    "No secure OS keyring backend is available. Configure Windows "
                    "Credential Manager, macOS Keychain, or Linux Secret Service."
                )
        except CredentialStoreError:
            raise
        except Exception as exc:
            raise CredentialStoreError("Could not initialize the OS credential store.") from exc

    @staticmethod
    def _validate_provider(provider: str) -> str:
        if not isinstance(provider, str):
            raise ValueError("Provider name must be a string.")
        name = provider.strip().lower()
        if not _PROVIDER_NAME.fullmatch(name):
            raise ValueError("Invalid provider name.")
        return name

    def set(self, provider: str, token: str) -> None:
        name = self._validate_provider(provider)
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Token must be a non-empty string.")
        self._keyring.set_password(_SERVICE_NAME, name, token.strip())

    def get(self, provider: str) -> str | None:
        name = self._validate_provider(provider)
        value = self._keyring.get_password(_SERVICE_NAME, name)
        return value if isinstance(value, str) and value.strip() else None

    def delete(self, provider: str) -> bool:
        name = self._validate_provider(provider)
        try:
            self._keyring.delete_password(_SERVICE_NAME, name)
        except self._keyring.errors.PasswordDeleteError:
            return False
        return True
