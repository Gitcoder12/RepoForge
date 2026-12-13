"""Tests for the secure OS credential store."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from repoforge.credentials import CredentialStore, CredentialStoreError


class FakeKeyring:
    def __init__(
        self,
        priority: float = 1.0,
        backend_module: str = "keyring.backends.SecretService",
    ):
        backend_type = type("FakeBackend", (), {"__module__": backend_module})
        self.backend = backend_type()
        self.backend.priority = priority
        self.values = {}
        delete_error = type("PasswordDeleteError", (Exception,), {})
        self.errors = SimpleNamespace(PasswordDeleteError=delete_error)

    def get_keyring(self):
        return self.backend

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def get_password(self, service, username):
        return self.values.get((service, username))

    def delete_password(self, service, username):
        key = (service, username)
        if key not in self.values:
            raise self.errors.PasswordDeleteError()
        del self.values[key]


def test_credential_store_round_trip_and_delete():
    keyring = FakeKeyring()
    store = CredentialStore(keyring)

    store.set("Sarvam", "  test-secret  ")

    assert store.get("sarvam") == "test-secret"
    assert store.delete("sarvam") is True
    assert store.get("sarvam") is None
    assert store.delete("sarvam") is False


def test_credential_store_rejects_insecure_backend():
    with pytest.raises(CredentialStoreError, match="secure OS keyring"):
        CredentialStore(FakeKeyring(priority=0))


def test_credential_store_rejects_positive_priority_plaintext_backend():
    with pytest.raises(CredentialStoreError, match="plaintext"):
        CredentialStore(
            FakeKeyring(
                priority=0.5,
                backend_module="keyrings.alt.file",
            )
        )


def test_credential_store_wraps_locked_backend_errors():
    class LockedKeyring(FakeKeyring):
        def get_password(self, service, username):
            raise type("KeyringLocked", (Exception,), {})()

    store = CredentialStore(LockedKeyring())
    with pytest.raises(CredentialStoreError, match="Could not read"):
        store.get("sarvam")


@pytest.mark.parametrize("provider", ["", "../sarvam", "provider name", "A" * 65])
def test_credential_store_rejects_invalid_provider_names(provider):
    store = CredentialStore(FakeKeyring())
    with pytest.raises(ValueError, match="Invalid provider"):
        store.get(provider)


def test_credential_store_rejects_empty_tokens():
    store = CredentialStore(FakeKeyring())
    with pytest.raises(ValueError, match="non-empty"):
        store.set("sarvam", "   ")
