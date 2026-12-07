"""Checkpointed Laser execution across benchmark-qualified models.

The caller supplies ranked candidates and verified model limits. Laser does not select
models, call providers directly, or apply repository mutations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil
from typing import Callable, Mapping, Sequence

from repoforge.model_routing import ModelSelection


class LaserError(RuntimeError):
    """Base Laser error."""


class LaserContextLimitError(LaserError):
    """Provider explicitly rejected the request for exceeding context capacity."""


class LaserNoCapacityError(LaserError):
    """No supplied qualified model can fit the request."""


class LaserExecutionError(LaserError):
    """Execution stopped because the invoker failed or output remained truncated."""


@dataclass(frozen=True)
class LaserModel:
    selection: ModelSelection
    context_window_tokens: int
    max_output_tokens: int

    def __post_init__(self) -> None:
        limits = (
            ("context_window_tokens", self.context_window_tokens),
            ("max_output_tokens", self.max_output_tokens),
        )
        for name, value in limits:
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.max_output_tokens >= self.context_window_tokens:
            raise ValueError("max_output_tokens must be smaller than context_window_tokens")


@dataclass(frozen=True)
class LaserResponse:
    text: str
    finish_reason: str = "stop"
    usage: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class LaserCheckpoint:
    task_id: str
    provider: str
    model: str
    continuation: int
    messages: tuple[Mapping[str, str], ...]
    partial_output: str
    status: str


@dataclass(frozen=True)
class LaserResult:
    text: str
    provider: str
    model: str
    continuations: int
    failovers: int
    checkpoints: int
    usage: Mapping[str, int]


def estimate_tokens(text: str) -> int:
    """Rough conservative estimate only; inject the provider tokenizer for exact counts."""
    return ceil(len(text) / 3)


class LaserEngine:
    def __init__(
        self,
        *,
        invoker: Callable[[ModelSelection, Sequence[Mapping[str, str]], int], LaserResponse],
        token_counter: Callable[[str], int] = estimate_tokens,
        checkpoint_writer: Callable[[LaserCheckpoint], None] | None = None,
        compactor: (
            Callable[[Sequence[Mapping[str, str]], int], Sequence[Mapping[str, str]]] | None
        ) = None,
        max_continuations: int = 3,
    ) -> None:
        if not callable(invoker) or not callable(token_counter):
            raise ValueError("invoker and token_counter must be callable")
        invalid_limit = (
            isinstance(max_continuations, bool)
            or not isinstance(max_continuations, int)
            or max_continuations < 0
        )
        if invalid_limit:
            raise ValueError("max_continuations must be a non-negative integer")
        self.invoker = invoker
        self.token_counter = token_counter
        self.checkpoint_writer = checkpoint_writer
        self.compactor = compactor
        self.max_continuations = max_continuations

    @staticmethod
    def _messages(messages: Sequence[Mapping[str, str]]) -> list[dict[str, str]]:
        result = []
        for item in messages:
            valid_role = isinstance(item, Mapping) and item.get("role") in {
                "system",
                "user",
                "assistant",
            }
            valid_content = isinstance(item, Mapping) and isinstance(item.get("content"), str)
            if not valid_role or not valid_content:
                raise ValueError("messages must contain role/content chat message mappings")
            result.append({"role": item["role"], "content": item["content"]})
        if not result:
            raise ValueError("messages must not be empty")
        return result

    def _checkpoint(
        self,
        task_id: str,
        candidate: LaserModel,
        continuation: int,
        messages: Sequence[Mapping[str, str]],
        partial: str,
        status: str,
    ) -> None:
        if self.checkpoint_writer is not None:
            profile = candidate.selection.profile
            self.checkpoint_writer(
                LaserCheckpoint(
                    task_id,
                    profile.provider,
                    profile.model,
                    continuation,
                    tuple(dict(item) for item in messages),
                    partial,
                    status,
                )
            )

    def execute(
        self,
        *,
        task_id: str,
        messages: Sequence[Mapping[str, str]],
        ranked_models: Sequence[LaserModel],
    ) -> LaserResult:
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be a non-empty string")
        if not ranked_models:
            raise LaserNoCapacityError("No benchmark-qualified Laser candidates were supplied")
        original = self._messages(messages)
        failures: list[str] = []
        checkpoint_count = 0

        for candidate_index, candidate in enumerate(ranked_models):
            if not isinstance(candidate, LaserModel):
                raise ValueError("ranked_models must contain LaserModel instances")
            working = [dict(item) for item in original]
            parts: list[str] = []
            usage: dict[str, int] = {}
            continuation = 0
            try:
                while True:
                    input_tokens = sum(self.token_counter(item["content"]) for item in working)
                    input_limit = candidate.context_window_tokens - candidate.max_output_tokens
                    if input_tokens > input_limit:
                        if self.compactor is None:
                            raise LaserNoCapacityError(
                                f"Prompt needs about {input_tokens} tokens; "
                                f"input budget is {input_limit}"
                            )
                        working = self._messages(self.compactor(working, input_limit))
                        compacted_tokens = sum(
                            self.token_counter(item["content"]) for item in working
                        )
                        if compacted_tokens > input_limit:
                            raise LaserNoCapacityError(
                                "Compactor output still exceeds the input budget"
                            )

                    self._checkpoint(
                        task_id, candidate, continuation, working, "".join(parts), "before_request"
                    )
                    checkpoint_count += int(self.checkpoint_writer is not None)
                    response = self.invoker(
                        candidate.selection, tuple(working), candidate.max_output_tokens
                    )
                    if not isinstance(response, LaserResponse) or not isinstance(
                        response.text, str
                    ):
                        raise LaserExecutionError("Invoker returned an invalid LaserResponse")
                    parts.append(response.text)
                    for key, value in response.usage.items():
                        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                            usage[key] = usage.get(key, 0) + value

                    if response.finish_reason not in {"length", "max_tokens"}:
                        final_text = "".join(parts)
                        self._checkpoint(
                            task_id, candidate, continuation, working, final_text, "completed"
                        )
                        checkpoint_count += int(self.checkpoint_writer is not None)
                        profile = candidate.selection.profile
                        return LaserResult(
                            final_text,
                            profile.provider,
                            profile.model,
                            continuation,
                            candidate_index,
                            checkpoint_count,
                            usage,
                        )

                    if continuation >= self.max_continuations:
                        raise LaserExecutionError(
                            "Output remained truncated after continuation limit"
                        )
                    working.extend(
                        [
                            {"role": "assistant", "content": response.text},
                            {
                                "role": "user",
                                "content": (
                                    "Continue exactly where you stopped; do not repeat prior text."
                                ),
                            },
                        ]
                    )
                    continuation += 1
            except LaserContextLimitError as exc:
                failures.append(f"{candidate.selection.profile.model}: {exc}")
                continue
            except LaserNoCapacityError as exc:
                failures.append(f"{candidate.selection.profile.model}: {exc}")
                continue
            except Exception as exc:
                # Only an explicit context-limit signal permits trying the next candidate.
                # Quota, authentication, network and unknown failures remain visible.
                raise LaserExecutionError(
                    f"Laser stopped on {candidate.selection.profile.model}: {exc}"
                ) from exc

        details = "; ".join(failures)
        raise LaserNoCapacityError("No supplied qualified model could fit the task. " + details)
