"""Reproducible defect-localization benchmark measuring File Recall@1/3/5 and MRR.

Evaluates a deterministic, offline lexical + knowledge-graph localizer over a
checked-in multi-file fixture repository containing both direct symbol defects
and harder implicit/indirect defects (to report honest negative results).
"""

from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from repoforge.graph import RepoKnowledgeGraph

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "when",
        "from",
        "that",
        "this",
        "into",
        "does",
        "not",
        "fail",
        "fails",
        "failing",
        "error",
        "bug",
        "issue",
        "returns",
        "wrong",
        "value",
        "after",
        "before",
        "should",
        "instead",
    }
)


@dataclass(frozen=True)
class LocalizationCase:
    """Single defect localization evaluation case."""

    case_id: str
    category: str
    query: str
    ground_truth_file: str


FIXTURE_FILES: dict[str, str] = {
    "src/app/__init__.py": '"""Fixture ecommerce service."""\n',
    "src/app/auth.py": (
        "def verify_jwt_signature(token: str, secret: str) -> bool:\n"
        "    return bool(token and secret)\n\n"
        "def issue_session_cookie(user_id: str) -> str:\n"
        "    return f'sid={user_id}'\n"
    ),
    "src/app/pricing.py": (
        "from app.tax import compute_vat_amount\n\n"
        "def calculate_cart_total(subtotal: float, tax_rate: float) -> float:\n"
        "    return subtotal + compute_vat_amount(subtotal, tax_rate)\n"
    ),
    "src/app/tax.py": (
        "def compute_vat_amount(amount: float, rate: float) -> float:\n"
        "    return round(amount * rate, 2)\n"
    ),
    "src/app/inventory.py": (
        "def reserve_warehouse_stock(sku: str, qty: int) -> bool:\n"
        "    return qty > 0 and bool(sku)\n"
    ),
    "src/app/shipping.py": (
        "def estimate_freight_days(zone: str, weight_kg: float) -> int:\n"
        "    return 2 if weight_kg < 10 else 5\n"
    ),
    "src/app/notifications.py": (
        "def dispatch_receipt_email(address: str, order_id: str) -> bool:\n"
        "    return '@' in address and bool(order_id)\n"
    ),
    "src/app/rate_limit.py": (
        "def consume_token_bucket(client_id: str, capacity: int) -> bool:\n"
        "    return capacity > 0 and bool(client_id)\n"
    ),
    "src/app/checkout.py": (
        "from app.inventory import reserve_warehouse_stock\n"
        "from app.notifications import dispatch_receipt_email\n"
        "from app.pricing import calculate_cart_total\n\n"
        "def finalize_order(user_email: str, sku: str, subtotal: float) -> dict:\n"
        "    total = calculate_cart_total(subtotal, 0.2)\n"
        "    reserved = reserve_warehouse_stock(sku, 1)\n"
        "    sent = dispatch_receipt_email(user_email, 'ord-1')\n"
        "    return {'total': total, 'reserved': reserved, 'sent': sent}\n"
    ),
    "src/app/config_defaults.py": ("DEFAULT_RETRY_BACKOFF = 3\nENABLE_LEGACY_MODE = False\n"),
    "tests/test_checkout.py": (
        "from app.checkout import finalize_order\n\n"
        "def test_finalize_order() -> None:\n"
        "    assert finalize_order('a@b.com', 'SKU1', 10.0)['total'] == 12.0\n"
    ),
}

BENCHMARK_CASES: tuple[LocalizationCase, ...] = (
    LocalizationCase(
        case_id="loc-01-direct-symbol",
        category="direct_symbol",
        query="verify_jwt_signature rejects valid tokens with empty signature check",
        ground_truth_file="src/app/auth.py",
    ),
    LocalizationCase(
        case_id="loc-02-tax-rounding",
        category="direct_symbol",
        query="compute_vat_amount rounds half-cent tax incorrectly on EU invoices",
        ground_truth_file="src/app/tax.py",
    ),
    LocalizationCase(
        case_id="loc-03-cart-total",
        category="direct_symbol",
        query="calculate_cart_total double-applies discount before VAT",
        ground_truth_file="src/app/pricing.py",
    ),
    LocalizationCase(
        case_id="loc-04-stock-reservation",
        category="direct_symbol",
        query="reserve_warehouse_stock allows negative warehouse quantity",
        ground_truth_file="src/app/inventory.py",
    ),
    LocalizationCase(
        case_id="loc-05-freight",
        category="module_keyword",
        query="estimate_freight_days returns 5 days for lightweight parcel shipping",
        ground_truth_file="src/app/shipping.py",
    ),
    LocalizationCase(
        case_id="loc-06-receipt-email",
        category="module_keyword",
        query="dispatch_receipt_email crashes when customer email has no domain",
        ground_truth_file="src/app/notifications.py",
    ),
    LocalizationCase(
        case_id="loc-07-token-bucket",
        category="module_keyword",
        query="consume_token_bucket permits burst traffic beyond capacity",
        ground_truth_file="src/app/rate_limit.py",
    ),
    LocalizationCase(
        case_id="loc-08-checkout-orchestration",
        category="graph_caller",
        query="finalize_order sends receipt email even when stock reservation returns false",
        ground_truth_file="src/app/checkout.py",
    ),
    LocalizationCase(
        case_id="loc-09-indirect-symptom",
        category="hard_indirect",
        query="checkout totals drift by one penny on European customer orders",
        ground_truth_file="src/app/tax.py",
    ),
    LocalizationCase(
        case_id="loc-10-implicit-config",
        category="hard_implicit",
        query="background worker pauses too long between transient network attempts",
        ground_truth_file="src/app/config_defaults.py",
    ),
)


def _tokenize(text: str) -> set[str]:
    raw = _TOKEN_RE.findall(text)
    tokens: set[str] = set()
    for tok in raw:
        low = tok.casefold()
        if low not in _STOPWORDS:
            tokens.add(low)
        for part in tok.split("_"):
            p = part.casefold()
            if len(p) >= 3 and p not in _STOPWORDS:
                tokens.add(p)
    return tokens


def rank_files_for_query(graph: dict[str, Any], query: str) -> list[dict[str, Any]]:
    """Deterministically rank non-test source files for a defect query using graph metadata."""
    q_tokens = _tokenize(query)
    nodes: dict[str, dict[str, Any]] = graph["nodes"]
    edges: list[dict[str, str]] = graph["edges"]

    imports_from: dict[str, set[str]] = {}
    for edge in edges:
        if edge["kind"] == "imports":
            imports_from.setdefault(edge["source"], set()).add(edge["target"])

    base_scores: dict[str, float] = {}
    for rel, node in nodes.items():
        if node.get("is_test"):
            continue
        score = 0.0
        path_tokens = _tokenize(rel.replace("/", " ").replace(".", " "))
        symbol_list = node.get("symbols", [])
        symbol_exact = {s.casefold() for s in symbol_list}
        symbol_parts = _tokenize(" ".join(symbol_list))
        call_parts = _tokenize(" ".join(node.get("call_hints", [])))

        # Strong weight for exact symbol match, moderate for path/subtoken/call overlap
        score += 12.0 * len(q_tokens & symbol_exact)
        score += 4.0 * len(q_tokens & symbol_parts)
        score += 3.0 * len(q_tokens & path_tokens)
        score += 1.5 * len(q_tokens & call_parts)
        base_scores[rel] = score

    # Mild 1-hop graph propagation from high-scoring callers to imported dependencies
    final_scores: dict[str, float] = dict(base_scores)
    for src, targets in imports_from.items():
        src_score = base_scores.get(src, 0.0)
        if src_score > 0:
            for tgt in targets:
                if tgt in final_scores:
                    final_scores[tgt] += 0.25 * src_score

    ranked = sorted(
        ({"file": rel, "score": round(score, 3)} for rel, score in final_scores.items()),
        key=lambda item: (-item["score"], item["file"]),
    )
    return ranked


def run_localization_benchmark() -> dict[str, Any]:
    """Run the checked-in localization fixture benchmark and compute Recall@1/3/5 and MRR."""
    with tempfile.TemporaryDirectory(prefix="repoforge_loc_bench_") as tmp:
        repo = Path(tmp)
        for rel, content in FIXTURE_FILES.items():
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        graph = RepoKnowledgeGraph(repo).build()
        case_results: list[dict[str, Any]] = []
        r1 = r3 = r5 = 0
        rr_sum = 0.0

        for case in BENCHMARK_CASES:
            ranked = rank_files_for_query(graph, case.query)
            files_ranked = [entry["file"] for entry in ranked]
            if case.ground_truth_file in files_ranked:
                rank = files_ranked.index(case.ground_truth_file) + 1
            else:
                rank = None

            hit1 = rank is not None and rank <= 1
            hit3 = rank is not None and rank <= 3
            hit5 = rank is not None and rank <= 5
            rr = (1.0 / rank) if rank is not None else 0.0

            r1 += int(hit1)
            r3 += int(hit3)
            r5 += int(hit5)
            rr_sum += rr

            case_results.append(
                {
                    "case_id": case.case_id,
                    "category": case.category,
                    "ground_truth": case.ground_truth_file,
                    "rank": rank,
                    "top_3": ranked[:3],
                    "hit_at_1": hit1,
                    "hit_at_3": hit3,
                    "hit_at_5": hit5,
                    "reciprocal_rank": round(rr, 4),
                }
            )

        n = len(BENCHMARK_CASES)
        return {
            "benchmark": "repoforge_defect_localization_v1",
            "total_cases": n,
            "recall_at_1": round(r1 / n, 4),
            "recall_at_3": round(r3 / n, 4),
            "recall_at_5": round(r5 / n, 4),
            "mrr": round(rr_sum / n, 4),
            "graph_summary": graph["summary"],
            "cases": case_results,
            "limitations": [
                "Synthetic 10-case fixture; does not substitute for SWE-bench or production repos.",
                (
                    "Lexical + import-graph ranking struggles on implicit behavioral queries "
                    "without shared symbol tokens."
                ),
            ],
        }


if __name__ == "__main__":
    print(json.dumps(run_localization_benchmark(), indent=2))
