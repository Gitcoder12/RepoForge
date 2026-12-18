import os
import pytest

if os.getenv("REPOFORGE_RUN_LIVE_PROVIDER_SMOKE") != "1":
    pytest.skip(
        "Manual live-provider smoke test; set REPOFORGE_RUN_LIVE_PROVIDER_SMOKE=1 to run.",
        allow_module_level=True,
    )

from repoforge.providers.openrouter import OpenRouterProvider

provider = OpenRouterProvider()

response = provider.generate(
    "Reply with exactly: RepoForge OpenRouter is working!"
)

print(response)