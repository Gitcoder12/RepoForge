# ARK + RepoForge Delivery Roadmap

**Status:** Frozen baseline + gated vision track  
**Accounting:** 35 unique items (28 baseline items, with items 14 and 22 covered by the vision track, plus V-01–V-09).  
**Rule:** This file is the shared roadmap. Keep the two repository copies identical. Update both in the same change.

## Operating rules

1. The original 28-item baseline below is frozen: do not reorder, renumber, split, or silently rewrite it.
2. The vision track is numbered V-01 through V-09 and is the only approved addition to the baseline.
3. V-01 and V-02 may start immediately, alongside baseline item 01.
4. V-03 through V-09 wait until baseline items 05–08 (the evidence loop) are complete.
5. Baseline item 14 is covered by V-06 and V-09; baseline item 22 is covered by V-04 and V-05. Do not execute either twice.
6. Future ideas go under **Post-Elite** without new numbered commitments.
7. No paid infrastructure, API budget, or external provisioning without explicit approval.
8. No PR merges without explicit approval. A green check is evidence, not merge authorization.
9. Mark an item complete only when its stated evidence exists. Do not infer completion from documentation or a successful local mock.

## Baseline track — original 28 items (frozen)

### Phase 0 — Unblock

**01. CI workflow in both repos.** Preserve existing checks; run tests and upload captured pytest output as an artifact.  
*Done when:* both repositories have green CI runs and retrievable pytest output artifacts.

**02. Run CI on all five existing open PRs.** Fix each PR on its own commit until its checks are green.  
*Done when:* all five PRs have their own captured green CI runs.

### Phase 1 — Close what's open

**03. Merge five existing PRs:** ARK #196 and #197; RepoForge #179, #180 and #181. Merge only after green CI and explicit approval.  
*Done when:* all five are merged and both default branches are green.

**04. Record test counts and dates from merged commits.** Previous baseline recorded on 2026-12-28: ARK 694; RepoForge 461. Re-run against the exact merged commits.  
*Done when:* both repositories record verified counts, commands, commit SHAs and dates.

### Phase 2 — Evidence loop

**05. RF-07.3 bundle export.** Convert a hash-chained audit record into an evidence bundle containing a manifest, digest and sanitized record.  
*Done when:* deterministic export tests verify bundle contents and digest.

**06. RF-08.x gate check.** Verify chain integrity, sanitization and required fields.  
*Done when:* valid bundles pass and malformed/tampered bundles fail closed.

**07. ARK-08.x consume and pin.** ARK ingests the bundle, pins its digest into the episode trace and can re-grade from evidence alone.  
*Done when:* replay verifies the pinned digest and reproduces the grade without contacting the source system.

**08. Joint test vector.** One valid bundle passes; three invalid bundles (tampered hash, missing field, unsanitized value) are blocked. No live model is required.  
*Done when:* the cross-repository end-to-end test is green and preserves evidence for all four cases.

### Phase 3 — Hygiene

**09. SECURITY.md in both repos.** Include disclosure contact, scope and threat-model summary.  
*Done when:* both files are present, accurate and linked from the README.

**10. Resolve stage-serial drift.** Document ARK-09/RF-09 as part of the larger serial, or renumber ironbox/repair-bench into existing stages. Choose one approach and commit it.  
*Done when:* serial references are consistent across code and documentation.

**11. Add mypy or pyright to verification.** Start with integrity-critical code: audit chain, policy and rollback hashes.  
*Done when:* the selected checker runs in CI on the scoped modules with documented exceptions.

**12. CODEOWNERS and short maintainers file.**  
*Done when:* ownership and maintenance responsibilities are explicit and linked.

**13. Prompt-library trust-boundary document.** RepoForge owns the library; ARK consumes it; document version pinning and SHA-256 verification.  
*Done when:* the document is linked from both READMEs and matches the implementation.

### Phase 4 — v1.0

**14. Covered by V-06 and V-09.** Do not execute separately.

**15. README evidence pass.** Update counts and dates; add gVisor/MCP/audit lines; state limits plainly (eBPF not built, gVisor selected but not deployment-verified, no live tool execution); mark RF-08 bridge delivered or "declared, not yet wired" according to evidence.  
*Done when:* every claim is backed by a test, artifact or explicit limitation.

**16. Tag v1.0.0 on both repos.** Release notes state what is proven and what is not claimed.  
*Done when:* both tags and releases point to verified commits and a stranger can clone, run and inspect the evidence.

### Phase 5 — Elite

**17. ATIF v2.0 trajectory export in ARK.** Add `ark run --export atif` and a round-trip parse test.  
*Done when:* exported trajectories parse back without loss of required fields.

**18. Rollout Card per benchmark run in both repos.** Show failed, errored and skipped counts and reporting rules.  
*Done when:* every benchmark report includes the card and its accounting rules.

**19. Shared schema.** One `rollout-card.schema.json` and one ATIF export shape used by both repos.  
*Done when:* both implementations validate against the same committed schema.

**20. MCP graph benchmark in RepoForge.** Measure token and tool-call reduction against a file-exploration baseline; read-only by default.  
*Done when:* reproducible baseline and graph results are published with identical task sets.

**21. Sandbox escape test suite in RepoForge.** Use a fixed defensive escape-case battery; gVisor mode must fail closed and never silently fall back to runc.  
*Done when:* all cases have captured results and no silent fallback is possible.

**22. Covered by V-04 and V-05.** Do not execute separately.

**23. Signed approval receipts in RepoForge.** Every write ties to approver, timestamp, paths and pre-write hashes.  
*Done when:* write operations produce verifiable receipts and invalid receipts are rejected.

**24. eBPF collector in ARK.** Capture process exec, file open and socket events; pin digest into episode trace. Missing telemetry fails closed.  
*Done when:* real collector output is captured, hashed and verified in an episode trace.

**25. Policy-as-code extraction.** One engine for both repos; decisions at intent, plan, tool-call, approval and output. Fail-closed default.  
*Done when:* both repos use the same tested policy engine at all required decision points.

**26. Constitution evaluation loop in ARK.** Constitution + scenario set + model ensemble produce an alignment vector.  
*Done when:* the vector is reproducible and includes model/scenario provenance and failure accounting.

**27. Deployed gVisor verification in RepoForge.** Use a real runner and capture version string, runsc output and a repository that ran.  
*Done when:* evidence proves the deployed runner used gVisor for the recorded run.

**28. Live tool-agent execution in ARK.** Only after items 24 and 27 are proven.  
*Done when:* live execution is gated by verified telemetry and deployed sandbox evidence, with captured end-to-end results.

## Vision track — required for the two core claims

The vision track turns the project claims into measurable capabilities:
- **ARK:** evaluates real AI models using documented, reproducible tasks and comparative scores.
- **RepoForge:** solves repositories under an explicit definition, benchmark and published failure taxonomy.

**V-01 — Define "solve".** Commit a one-page definition before benchmark implementation. Primary task: resolve a described issue. Bootstrap-to-runnable is a prerequisite/diagnostic outcome; passing the existing test suite is validation evidence where a suite exists, not a substitute for issue acceptance. Define benchmark repo classes, pre-registered pass/fail rules and named failure classes. Initial classes: Python-only; multi-language; no-test-suite; monorepo. A task passes only when its pre-written acceptance criteria are met, required checks pass (or the no-test-suite validation protocol passes), no unrelated scope is changed, and the run is reproducible. Failures must be counted, not discarded.  
*Done when:* a stranger can decide whether a proposed task is in scope and independently classify its result.

**V-02 — Inspect RepoForge's credential vault.** Document the security properties actually enforced, its interface contract and a decision to reuse, wrap or build fresh for ARK.  
*Done when:* the assessment cites inspected code/tests and records the decision with reasons.

**V-03 — ARK credential and provider adapter design.** Based on V-02, specify an ARK-owned provider credential boundary and narrow adapters for OpenAI, Anthropic and local vLLM/Ollama. No plaintext fallback; no implicit provider switching; no secrets in logs or artifacts.  
*Done when:* a reviewed interface/security contract and implementation plan exist. Starts only after items 05–08.

**V-04 — Real-model task suite.** Define multi-turn, tool-using tasks with outcomes verified from final state; keep synthetic GridWorld as the deterministic unit-test layer. Target at least one real model, three harnesses and 100 cases.  
*Done when:* the suite records model, harness, case and final-state outcome with failed/errored/skipped counts. Starts only after items 05–08.

**V-05 — ARK comparative scoring and published result.** `ark compare` reports model-by-model scores across perturbation families. Publish an initial comparison of two models × 100 cases × one perturbation family.  
*Done when:* the exact command, model identifiers, task-set version, raw result artifact and comparative score are published. Starts only after items 05–08.

**V-06 — RepoForge benchmark task set.** Build 20–50 pre-registered tasks across the V-01 repo classes, with pass/fail criteria and failed runs included.  
*Done when:* the versioned task set and scoring protocol are committed and reproducible. Starts only after items 05–08.

**V-07 — RepoForge bootstrap contract.** Add an RF-05.x contract that detects language, package manager, build and test commands and emits a reviewable `.bootstrap` contract.  
*Done when:* fixtures across the declared repo classes produce validated contracts and unsupported/ambiguous cases fail safely. Starts only after items 05–08.

**V-08 — RepoForge failure-class taxonomy and solve-rate report.** Name unsupported or failed classes and publish the solve rate across the benchmark, including all failed, errored and skipped runs.  
*Done when:* a stranger can inspect the benchmark report and identify exactly what RepoForge solves and does not solve. Starts only after items 05–08.

**V-09 — Vision claim release gate.** Reconcile the measured ARK and RepoForge results with README claims and v1.0 release notes; do not claim capabilities that lack evidence. This covers baseline item 14.  
*Done when:* the two core claims are supported by reproducible results and explicit limitations. Starts only after items 05–08.

## Interleave and dependency gate

| Work | May start | Must wait for |
|---|---|---|
| Baseline item 01 | Now | Nothing |
| V-01 | Now | Nothing |
| V-02 | Now | Nothing |
| Baseline items 02–04 | After item 01 is green | Item 01 |
| Baseline items 05–08 | After PR/CI baseline is ready | Items 01–04 |
| V-03–V-09 | Only after evidence loop | Baseline items 05–08 |

**Accounting:** 35 unique items = 28 baseline slots + 9 vision items − 2 covered baseline items (14 and 22).

## Pre-provision checklist (inventory only; no spending)

- Check availability of a gVisor-capable Linux runner.
- Check availability of a controlled model API budget.
- Check availability of an eBPF-capable Linux host.
- Record available/missing status. Do not purchase, provision or incur usage charges without approval.

## Post-Elite

Future ideas are recorded here without adding numbered commitments to the frozen 35-item scope.

- **ARK RC (Cross-Model Remote Control & Shared Memory):** Model-agnostic, permission-scoped shared memory and working-state synchronization across multiple AI providers (ChatGPT, Claude, Gemini, Grok, local models), with explicit human approval, audit provenance, and fail-closed data boundaries. Start with scoped shared memory + working-state sync before live multi-model task collaboration.

