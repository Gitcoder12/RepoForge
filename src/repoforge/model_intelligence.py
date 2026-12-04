"""Model intelligence registry and evidence-aware combination recommendations.

The bundled registry is a discovery seed, not a live source of model availability,
context limits, or prices. Unknown specifications are deliberately represented
as None rather than guessed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable


@dataclass(frozen=True)
class ModelRecord:
    provider: str
    company: str
    family: str
    model_id: str | None
    capabilities: tuple[str, ...]
    adapter_supported: bool
    context_window: int | None = None
    max_output_tokens: int | None = None
    input_price_per_million: float | None = None
    output_price_per_million: float | None = None
    source_url: str = ""
    verification_status: str = "discovery_only"
    notes: str = "Verify exact model ID and specifications with the provider before use."

    def to_dict(self) -> dict:
        return asdict(self)


# Provider families are discovery entries. Exact IDs are only populated where
# RepoForge already documents an explicit endpoint target.
MODEL_REGISTRY: tuple[ModelRecord, ...] = (
    ModelRecord(
        "openai",
        "OpenAI",
        "GPT / reasoning models",
        None,
        ("coding", "reasoning", "tool_use", "vision"),
        True,
        source_url="https://platform.openai.com/docs/models",
    ),
    ModelRecord(
        "openai",
        "OpenAI",
        "GPT-6.2 Astra",
        "gpt-6.2-astra",
        ("coding", "reasoning", "tool_use"),
        True,
        source_url="https://platform.openai.com/docs/models",
        notes="Existing RepoForge Model Lab preset; confirm account availability.",
    ),
    ModelRecord(
        "openai",
        "OpenAI",
        "GPT-6.2 Sol",
        "gpt-6.2-sol",
        ("coding", "general", "tool_use"),
        True,
        source_url="https://platform.openai.com/docs/models",
        notes="Existing RepoForge Model Lab preset; confirm account availability.",
    ),
    ModelRecord(
        "anthropic",
        "Anthropic",
        "Claude Sonnet family",
        None,
        ("coding", "reasoning", "long_context", "tool_use", "vision"),
        False,
        source_url="https://docs.anthropic.com/en/docs/about-claude/models",
        notes="Use the OpenRouter adapter if an exact supported Claude ID is configured.",
    ),
    ModelRecord(
        "anthropic",
        "Anthropic",
        "Claude Opus family",
        None,
        ("coding", "reasoning", "long_context", "tool_use", "vision"),
        False,
        source_url="https://docs.anthropic.com/en/docs/about-claude/models",
    ),
    ModelRecord(
        "google",
        "Google",
        "Gemini Pro family",
        None,
        ("coding", "reasoning", "long_context", "tool_use", "vision"),
        False,
        source_url="https://ai.google.dev/gemini-api/docs/models",
    ),
    ModelRecord(
        "google",
        "Google",
        "Gemini Flash family",
        None,
        ("coding", "general", "long_context", "tool_use", "vision"),
        False,
        source_url="https://ai.google.dev/gemini-api/docs/models",
    ),
    ModelRecord(
        "deepseek",
        "DeepSeek",
        "DeepSeek chat / reasoning",
        None,
        ("coding", "reasoning", "general"),
        True,
        source_url="https://api-docs.deepseek.com/",
    ),
    ModelRecord(
        "deepseek",
        "DeepSeek",
        "DeepSeek Flash",
        "deepseek-flash",
        ("coding", "general"),
        True,
        source_url="https://api-docs.deepseek.com/quick_start/pricing/",
        notes="Existing RepoForge Model Lab preset; verify current endpoint availability.",
    ),
    ModelRecord(
        "xai",
        "xAI",
        "Grok family",
        None,
        ("coding", "reasoning", "tool_use", "vision"),
        False,
        source_url="https://docs.x.ai/",
    ),
    ModelRecord(
        "meta",
        "Meta",
        "Llama family",
        None,
        ("coding", "general", "reasoning", "local_deployment"),
        False,
        source_url="https://www.llama.com/",
    ),
    ModelRecord(
        "mistral",
        "Mistral AI",
        "Mistral / Codestral family",
        None,
        ("coding", "general", "tool_use"),
        False,
        source_url="https://docs.mistral.ai/",
    ),
    ModelRecord(
        "qwen",
        "Alibaba Qwen",
        "Qwen family",
        None,
        ("coding", "reasoning", "multilingual", "local_deployment"),
        False,
        source_url="https://qwen.readthedocs.io/",
    ),
    ModelRecord(
        "microsoft",
        "Microsoft",
        "Phi family",
        None,
        ("general", "local_deployment", "edge"),
        False,
        source_url="https://azure.microsoft.com/en-us/products/phi",
    ),
    ModelRecord(
        "nvidia",
        "NVIDIA",
        "Nemotron family",
        None,
        ("reasoning", "tool_use", "local_deployment"),
        False,
        source_url="https://build.nvidia.com/",
    ),
    ModelRecord(
        "cohere",
        "Cohere",
        "Command family",
        None,
        ("reasoning", "retrieval", "tool_use"),
        False,
        source_url="https://docs.cohere.com/",
    ),
    ModelRecord(
        "zhipu",
        "Zhipu AI",
        "GLM family",
        None,
        ("coding", "reasoning", "tool_use"),
        False,
        source_url="https://open.bigmodel.cn/dev/api",
    ),
    ModelRecord(
        "moonshot",
        "Moonshot AI",
        "Kimi family",
        None,
        ("reasoning", "long_context", "coding"),
        False,
        source_url="https://platform.moonshot.ai/docs",
    ),
    ModelRecord(
        "groq",
        "Groq",
        "Hosted open-model inference",
        None,
        ("coding", "general", "low_latency"),
        True,
        source_url="https://console.groq.com/docs/models",
        notes="Groq is an inference provider; underlying model availability changes.",
    ),
    ModelRecord(
        "ollama",
        "Ollama ecosystem",
        "Local model catalogue",
        "llama3.2",
        ("coding", "general", "local_deployment", "privacy"),
        True,
        source_url="https://ollama.com/library/llama3.2",
        notes="Existing RepoForge Model Lab preset; local service/model must be installed.",
    ),
    ModelRecord(
        "openrouter",
        "OpenRouter",
        "Multi-provider model gateway",
        None,
        ("model_routing", "provider_comparison"),
        True,
        source_url="https://openrouter.ai/models",
        notes="Gateway rather than a model developer; use exact upstream model IDs.",
    ),
)


@dataclass(frozen=True)
class Combination:
    name: str
    roles: tuple[str, ...]
    rationale: str
    execution: str
    estimated_cost: str = "unknown_until_priced"
    requires_human_approval: bool = True


RECIPES: dict[str, tuple[Combination, ...]] = {
    "security": (
        Combination(
            "independent-security-review",
            ("code_auditor", "independent_critic", "static_scanner"),
            "Separate discovery from adversarial review; deterministic scanners provide evidence.",
            "parallel_analysis_then_reconcile",
        ),
        Combination(
            "security-patch-verification",
            ("patch_author", "security_reviewer", "test_runner"),
            "One model proposes a bounded patch; independent review and actual tests gate it.",
            "sequential_review_and_validation",
        ),
    ),
    "debugging": (
        Combination(
            "debug-and-challenge",
            ("root_cause_analyst", "alternative_hypothesis_reviewer", "test_runner"),
            "Compare independent hypotheses before accepting a minimal fix.",
            "parallel_hypotheses_then_test",
        ),
    ),
    "architecture": (
        Combination(
            "architecture-triangulation",
            ("architecture_analyst", "tradeoff_critic", "requirements_checker"),
            "Independent designs expose trade-offs and missing constraints.",
            "parallel_design_then_synthesis",
        ),
    ),
    "testing": (
        Combination(
            "test-design-and-review",
            ("test_designer", "edge_case_critic", "test_runner"),
            "Generate tests, challenge boundary coverage, then execute only "
            "in a trusted isolated environment.",
            "design_review_then_execution",
        ),
    ),
    "documentation": (
        Combination(
            "docs-from-source",
            ("source_reader", "documentation_writer", "fact_checker"),
            "Ground documentation in source and verify claims against implementation.",
            "sequential_grounding_and_review",
        ),
    ),
    "performance": (
        Combination(
            "profile-before-optimize",
            ("performance_analyst", "optimization_author", "benchmark_runner"),
            "Require measured baseline and repeatable benchmarks before accepting optimization.",
            "profile_patch_benchmark",
        ),
    ),
    "research": (
        Combination(
            "research-synthesis",
            ("source_researcher", "skeptical_reviewer", "evidence_synthesizer"),
            "Separate evidence collection, critique, and synthesis; cite primary sources.",
            "parallel_research_then_synthesis",
        ),
    ),
    "general": (
        Combination(
            "plan-implement-verify",
            ("task_analyst", "patch_author", "independent_reviewer", "test_runner"),
            "A compact workflow for ordinary repository tasks.",
            "plan_patch_review_validate",
        ),
    ),
}

TASK_KEYWORDS = {
    "security": ("security", "vulnerability", "secret", "injection", "auth", "permission", "cve"),
    "debugging": ("debug", "bug", "crash", "exception", "failure", "traceback"),
    "architecture": ("architecture", "design", "module", "refactor", "dependency"),
    "testing": ("test", "coverage", "pytest", "regression", "edge case"),
    "documentation": ("documentation", "docs", "readme", "tutorial"),
    "performance": ("performance", "latency", "slow", "optimize", "memory", "throughput"),
    "research": ("research", "paper", "literature", "benchmark", "hypothesis"),
}


def list_models(provider: str | None = None, *, include_discovery: bool = True) -> list[dict]:
    """Return registry entries, optionally filtered by provider."""
    selected = [
        item
        for item in MODEL_REGISTRY
        if (provider is None or item.provider == provider.strip().lower())
        and (include_discovery or item.model_id is not None)
    ]
    return [item.to_dict() for item in selected]


def classify_task(task: str) -> str:
    """Map a natural-language task to a conservative recommendation category."""
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    normalized = task.casefold()
    for category, keywords in TASK_KEYWORDS.items():
        if any(word in normalized for word in keywords):
            return category
    return "general"


def recommend_combinations(task: str, *, budget: str = "balanced") -> dict:
    """Recommend reviewable role-based recipes; never calls providers or spends money."""
    if budget not in {"low", "balanced", "quality"}:
        raise ValueError("budget must be low, balanced, or quality")
    category = classify_task(task)
    recipes = RECIPES[category]
    recommendations = []
    for recipe in recipes:
        roles = list(recipe.roles)
        if budget == "low" and len(roles) > 3:
            roles = roles[:3]
        recommendations.append(
            {
                **asdict(recipe),
                "roles": roles,
                "budget_profile": budget,
                "model_assignment": _assign_models(roles, budget),
                "selection_policy": "benchmark_and_verify_before_adoption",
            }
        )
    return {
        "task": task,
        "category": category,
        "budget_profile": budget,
        "recommendations": recommendations,
        "safety_note": (
            "Recommendations only. No model is called, no API cost is incurred, "
            "and no repository files are changed. Validate each proposed patch with "
            "deterministic tools and require human approval for writes."
        ),
    }


def _assign_models(roles: Iterable[str], budget: str) -> list[dict[str, str]]:
    """Map roles to candidate model families without asserting a universal winner."""
    candidates = {
        "low": [
            ("primary", "DeepSeek / cost-conscious hosted model"),
            ("reviewer", "local Ollama model or independent low-cost endpoint"),
            ("validator", "deterministic test and static-analysis tools"),
        ],
        "balanced": [
            ("primary", "configured coding-capable model (OpenAI / DeepSeek / Claude via gateway)"),
            ("reviewer", "different provider family (Claude / Gemini / GPT)"),
            ("validator", "deterministic test and static-analysis tools"),
        ],
        "quality": [
            ("primary", "frontier reasoning/coding model (select exact available endpoint)"),
            ("reviewer", "independent frontier model from another provider"),
            ("critic", "third model or specialist security/reasoning model"),
            ("validator", "deterministic test, static-analysis and benchmark tools"),
        ],
    }[budget]
    result = []
    for index, role in enumerate(roles):
        candidate = candidates[min(index, len(candidates) - 1)]
        result.append({"role": role, "candidate": candidate[1]})
    return result
