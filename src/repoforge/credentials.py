"""Secure provider credential storage backed by the operating-system keyring.

Secrets are never written to repository files, JSON configuration, or logs.
Install the optional vault extra to enable this feature.
"""

from __future__ import annotations

import re
from typing import Any


_PROVIDER_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SERVICE_NAME = "repoforge"
_SECURE_BACKEND_MODULES = {
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.SecretService",
}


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
            backend_module = type(backend).__module__
            if (
                float(getattr(backend, "priority", 0)) <= 0
                or backend_module not in _SECURE_BACKEND_MODULES
            ):
                raise CredentialStoreError(
                    "No supported secure OS keyring backend is available. Configure Windows "
                    "Credential Manager, macOS Keychain, or Linux Secret Service; "
                    "plaintext and third-party file backends are not accepted."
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
        try:
            self._keyring.set_password(_SERVICE_NAME, name, token.strip())
        except Exception as exc:
            raise CredentialStoreError("Could not write to the OS credential store.") from exc

    def get(self, provider: str) -> str | None:
        name = self._validate_provider(provider)
        try:
            value = self._keyring.get_password(_SERVICE_NAME, name)
        except Exception as exc:
            raise CredentialStoreError("Could not read from the OS credential store.") from exc
        return value if isinstance(value, str) and value.strip() else None

    def delete(self, provider: str) -> bool:
        name = self._validate_provider(provider)
        try:
            self._keyring.delete_password(_SERVICE_NAME, name)
        except self._keyring.errors.PasswordDeleteError:
            return False
        except Exception as exc:
            raise CredentialStoreError("Could not delete from the OS credential store.") from exc
        return True
