# RepoBox Benchmarks & Honest Limitations

This document records reproducible, offline benchmark results for RepoForge's knowledge graph and defect-localization subsystem. No numbers are invented, and negative results are explicitly reported.

## 1. Defect Localization Benchmark (`repoforge_defect_localization_v1`)

**Command:**

```bash
python -m repoforge.benchmarks.localization
```

**Environment:** Python 3.13.11 (Windows 11, CPU-only, zero external API calls).

### Summary Metrics (10-Case Checked-In Fixture)

| Metric | Measured Value | Notes |
|---|---:|---|
| **File Recall@1** | **0.80** (8/10) | All 8 direct-symbol, module-keyword, and caller cases ranked #1 |
| **File Recall@3** | **0.80** (8/10) | Same 8 cases |
| **File Recall@5** | **0.90** (9/10) | 1 implicit config case falls in top 5 via tie-break |
| **MRR** | **0.835** | Mean Reciprocal Rank across all 10 cases |

### Honest Negative Results & Failure Modes

1. **`loc-09-indirect-symptom` (`hard_indirect`, rank 10/10, RR = 0.10):**
   - *Query:* `"checkout totals drift by one penny on European customer orders"` → Ground truth: `src/app/tax.py`.
   - *Why it failed:* Lexical matching hits `checkout.py`, and 1-hop import propagation boosts `pricing.py`, but `tax.py` is 2 hops away (`checkout -> pricing -> tax`) with no shared lexical tokens (`"penny"`, `"European"` do not appear in `compute_vat_amount`).
2. **`loc-10-implicit-config` (`hard_implicit`, rank 4/10, RR = 0.25):**
   - *Query:* `"background worker pauses too long between transient network attempts"` → Ground truth: `src/app/config_defaults.py`.
   - *Why it failed:* Pure lexical + import-graph ranking scores `0.0` across every file when the bug report uses synonyms (`pauses` vs `DEFAULT_RETRY_BACKOFF`) rather than code identifiers; rank 4 is purely alphabetical tie-breaking, not semantic retrieval.

## 2. Incremental Knowledge Graph Re-Indexing

- **Test:** `tests/test_graph_and_localization.py::test_knowledge_graph_incremental_reindex_500_files_under_2s`
- **Setup:** Synthetic 500-file Python dependency chain; 1 file mutated after initial build.
- **Result:** `499` SHA-256 cache hits, `1` file re-parsed, wall-clock re-index time **< 2.0s** (asserted in CI on Linux, macOS, and Windows).

## 3. Docker OS Sandbox Boundary

- Host execution of target repository tests remains strictly fail-closed (`blocked_unisolated`).
- `--sandbox docker` enforces `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--pids-limit`, `--memory`, `--cpus`, `--user 65534:65534`, `/workspace:ro`, zero host environment secrets, and wall-clock timeout cleanup (`docker rm -f`).
- **Limitation:** Container isolation depends on the host kernel and Docker runtime; RepoForge does not claim VM-level isolation.
