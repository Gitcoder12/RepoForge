"""Provider interfaces and implementations for the installable RepoForge package."""

from repoforge.providers.compatible import OpenAICompatibleProvider
from repoforge.providers.errors import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from repoforge.providers.factory import PROVIDER_DEFINITIONS, ProviderFactory
from repoforge.providers.failover import (
    GenerationResult,
    ProviderAttempt,
    ProviderFailoverExhaustedError,
    StandbyProviderPool,
)
from repoforge.providers.mock import MockProvider
from repoforge.providers.resilience import (
    CircuitBreaker,
    CircuitSnapshot,
    ResilientStandbyProviderPool,
)

__all__ = [
    "MockProvider",
    "OpenAICompatibleProvider",
    "ProviderFactory",
    "PROVIDER_DEFINITIONS",
    "ProviderError",
    "ProviderConfigurationError",
    "ProviderAuthenticationError",
    "ProviderRateLimitError",
    "ProviderTimeoutError",
    "ProviderConnectionError",
    "ProviderResponseError",
    "ProviderRequestError",
    "ProviderAttempt",
    "GenerationResult",
    "ProviderFailoverExhaustedError",
    "StandbyProviderPool",
    "CircuitBreaker",
    "CircuitSnapshot",
    "ResilientStandbyProviderPool",
]
