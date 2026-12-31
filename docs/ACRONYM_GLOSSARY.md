# RepoForge Acronym Glossary

This glossary defines the short labels used to navigate RepoForge. The RF-01 through RF-08 lifecycle remains fixed. These labels do not require renaming existing Python modules, packages or CLI commands.

## Core lifecycle

| Stage | Acronym / label | Full name | Responsibility |
|---|---|---|---|
| RF-01 | RADAR | Repository Discovery & Acquisition Radar | Discover and inventory repository and model candidates. |
| RF-02 | REPOBOX | Repository Isolation & Workspace | Import and isolate target repositories for controlled work. |
| RF-03 | XRAY | Repository X-Ray & Reverse Engineering | Map structure, symbols, dependencies and interfaces. |
| RF-04 | GUARD | Governance, Understanding, Assessment, Risk & Defence | Classify repositories and enforce policy and safety boundaries. |
| RF-05 | FORGE | Fix Orchestration, Repair & Generation Engine | Plan and perform explicitly approved engineering changes. |
| RF-06 | TEST | Testing, Evaluation & System Verification | Discover and run permitted tests; verify repairs and regressions. |
| RF-07 | TRACE | Tracking, Recording, Auditing & Change Evidence | Preserve logs, repair history, audit records and upgrade evidence. |
| RF-08 | ARKLINK | ARK Integration & Knowledge Bridge | Exchange validated prompts, metadata and safety evidence with ARK. |

## Specialist modules

| Short label | Existing module / capability | Purpose |
|---|---|---|
| BSM | Blacksmith | Bounded repository inspection and repair previews. |
| RDICT | RepoDictionary | Index source files, symbols, imports and local relationships. |
| MEGA | Megazords | Analyse complementary capabilities across repositories. |
| RNET | RepoNet | Cluster related repositories and identify strengthening opportunities. |
| RBAND | RepoBand | Classify repository risk and enforce proportional change budgets. |
| RHIST | RepoHistory | Store and verify solved repair history. |
| RLOG | RepoLogs | Record redacted engineering events. |
| RFEED | RepoFeed | Discover and catalogue GitHub repositories. |
| RBOX | RepoBox | Manage isolated repository workspaces. |
| PIL | Prompt Intelligence Library | Store versioned prompts and paired evaluation probes. |
| RRANK | RepoRank | Heuristic repository hygiene and quality ranking. |

## Naming and execution rules

1. Keep RF-01 through RF-08 as the only top-level lifecycle stages.
2. Use decimal sub-serials for new capabilities within an existing stage.
3. Prefer extending an existing module before creating a new independent module.
4. Keep existing import paths, Python module names and CLI commands stable unless a separately reviewed migration is approved.
5. RepoForge is read-only by default. Any mutation must follow its explicit approval and validation contracts.
6. A successful test run is evidence for the tested scope, not proof of general repository correctness.
