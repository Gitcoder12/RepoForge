# RepoForge Architecture Mind Map

> **Scope:** canonical installable package under `src/repoforge/` (package version `0.6.0`).
> This map describes the current source layout and verified code relationships. It is not a roadmap
> and does not imply that every module is part of one execution pipeline.

## 1. System mind map

```mermaid
mindmap
  root((RepoForge))
    User interface
      CLI
      Scan modes
    Repository understanding
      Blacksmith
      RepoDictionary
      Repository inventory
      Scan modes
      Random audit
    Engineering workflow
      ForgeWorkflow
      Strategist and planning
      ActionRunner
      Validator
      TestForge
      GitManager
      Upgrades
    AI and model layer
      AIOrchestrator
      Model discovery
      Model lab
      Model routing
      Provider adapters
        Compatible
        Mock
        Factory
        Failover
    Context and knowledge
      MemoryContextStore
      RAG server
      RAG store
      TruthStream bridge
      TruthStream client
    Governance and operations
      PolicyEngine
      Warden
      Crucible
      Resource governor
      Resources
      Discipline
      Logger
      Stream
      Reviewer intake and store
      Laser
      Favorites
      Dictionary
      Megazord
```

## 2. Runtime connection map

The solid arrows below represent direct orchestration or dependency relationships visible in the
current package. Dashed arrows indicate optional or supporting relationships; they should not be
read as mandatory calls on every run.

```mermaid
flowchart TD
    USER["User / terminal"] --> CLI["cli.py · Typer CLI"]

    CLI --> FORGE["forge.py · ForgeWorkflow"]
    CLI --> BLACKSMITH["blacksmith.py · Blacksmith"]
    CLI --> INDEX["dictionary.py · CodebaseIndexer"]
    CLI --> VALIDATOR["validator.py · Validator"]
    CLI --> TESTS["testing.py · TestForge"]
    CLI --> MEMORY["memory.py · MemoryContextStore"]
    CLI --> MEGA["megazord.py · Megazord analysis"]
    CLI --> ROUTING["model discovery / lab / routing commands"]

    FORGE --> BLACKSMITH
    FORGE --> INDEX
    FORGE --> MEMORY
    FORGE --> TESTS
    FORGE --> VALIDATOR
    FORGE --> ACTIONS["action_runner.py · ActionRunner"]

    ACTIONS --> POLICY["policy.py · PolicyEngine"]
    BLACKSMITH --> POLICY
    BLACKSMITH --> UPGRADES["upgrades.py · UpgradePlanner"]
    MEGA --> BLACKSMITH

    FORGE -. "optional selected provider" .-> ORCH["orchestrator.py · AIOrchestrator"]
    ORCH --> ROUTER["model_routing.py · ModelSelector"]
    ORCH --> FACTORY["providers/factory.py"]
    FACTORY --> PROVIDERS["providers/* adapters"]
    PROVIDERS --> BASE["providers/base.py"]

    CLI --> RAG["rag/server.py"]
    RAG --> STORE["rag/store.py"]
    FORGE -. "loads repository-scoped notes" .-> MEMORY
    CLI --> SECURITY["security/* · standalone safety components"]
    CLI --> RESOURCE["resource_governor.py / resources.py"]
    CLI --> REVIEW["reviewer_intake.py / reviewer_store.py"]
    CLI --> TRUTH["truthstream_bridge.py / truthstream_client.py"]
```

**Important boundary:** Warden and Crucible are security components in the package, but this diagram
does not claim that ForgeWorkflow automatically invokes them. Likewise, RAG, TruthStream,
resource governance and reviewer intake are supporting subsystems, not mandatory stages in every
Forge run. Confirm a call site before treating any dotted relationship as a hard runtime dependency.

## 3. Main Forge execution path

```mermaid
flowchart LR
    A["Request + target repository"] --> B["Blacksmith inspection"]
    B --> C["RepoDictionary index"]
    C --> D["Forge planning / context"]
    D --> E{"AI proposal requested?"}
    E -- "No" --> F["Report findings / plan"]
    E -- "Yes, provider explicitly selected" --> G["AIOrchestrator + provider"]
    G --> H["Parse and constrain proposed actions"]
    H --> I{"Explicit --apply and exact approved paths?"}
    I -- "No" --> F
    I -- "Yes" --> J["ActionRunner preflight"]
    J --> K["PolicyEngine checks"]
    K --> L{"Repository and path policy allows?"}
    L -- "No" --> M["Blocked + report"]
    L -- "Yes" --> N["Apply permitted create/modify actions"]
    N --> O["Static validation / result"]
    F --> P["Result and report"]
    M --> P
    O --> P
```

### Test execution boundary

```mermaid
flowchart TD
    A["TestForge / Validator test request"] --> B["Discover tests and build a plan"]
    B --> C{"Verified OS-isolated runner available?"}
    C -- "No" --> D["Do not execute target code"]
    C -- "Yes" --> E["Future separately reviewed execution boundary"]
```

The current project status states that target-repository test execution is blocked because a
verified OS-isolated runner is not available. Test discovery/planning is not sandboxing. Do not
interpret a timeout, subprocess wrapper, or filtered environment as isolation.

## 4. Canonical package module index

| Area | Module(s) | Responsibility / relationship |
|---|---|---|
| Entry points | `__init__.py`, `__main__.py`, `cli.py` | Package identity, module launch, Typer commands. |
| Main workflow | `forge.py` | Coordinates inspection, indexing, memory, test planning, validation and approved actions. |
| Repository inspection | `blacksmith.py`, `repo_inventory.py`, `scan_modes.py`, `random_audit.py` | Bounded repository scans, inventory and audit workflows. |
| Code structure | `dictionary.py` | Builds a structural symbol/import/dependency index; not a complete compiler or security verdict. |
| Planning and upgrades | `base.py`, `models.py`, `discipline.py`, `upgrades.py`, `favorites.py`, `megazord.py` | Shared agent/model types, planning discipline, upgrade suggestions, preferences and repository-combination analysis. |
| Mutation and Git | `action_runner.py`, `policy.py`, `git_manager.py`, `target_workspace.py`, `safe_rsi.py` | Approved file actions, fail-closed policy, Git state, workspace boundaries and controlled repair support. |
| Validation and tests | `validator.py`, `testing.py` | Static checks and test discovery/planning; target test execution remains restricted. |
| Memory and context | `memory.py` | User-controlled, repository-scoped context stored outside target repositories. |
| AI control | `orchestrator.py`, `model_discovery.py`, `model_lab.py`, `model_routing.py` | Explicit provider registration, model discovery/evaluation and benchmark-qualified selection. |
| Provider adapters | `providers/base.py`, `compatible.py`, `errors.py`, `factory.py`, `failover.py`, `mock.py` | Provider contracts, compatibility, errors, construction, failover and test doubles. |
| Retrieval | `rag/server.py`, `rag/store.py` | Optional RAG service and storage. |
| Security | `security/warden.py`, `security/crucible.py` | Standalone safety analysis components; do not assume automatic Forge integration without a call site. |
| Resource / telemetry | `resource_governor.py`, `resources.py`, `logger.py`, `stream.py` | Resource controls, resource metadata, logging and streaming utilities. |
| Integrations | `truthstream_bridge.py`, `truthstream_client.py` | TruthStream integration boundary. |
| Review workflow | `reviewer_intake.py`, `reviewer_store.py` | Reviewer-request intake and persistence. |
| Specialized engine | `laser.py` | LASER subsystem; see its dedicated design note. |

## 5. How to read the arrows

- **Calls / orchestrates:** one component directly constructs or invokes another.
- **Uses / depends on:** a component imports a helper or policy boundary.
- **Optional:** only active when a command, configuration, or explicitly selected provider requests it.
- **Standalone:** exists in the package but is not proven to be on the main Forge execution path.
- **Legacy root modules:** Python files at the repository root and other parallel trees are intentionally
  excluded from this canonical package map. Packaging metadata discovers `src/repoforge/*`; do not
  infer that a root-level file is installed or called by the canonical CLI.

## 6. Source of truth and maintenance

When a module is added, removed, moved, or connected:

1. Update the module index and the relevant Mermaid diagram in this file.
2. Verify the relationship from imports or call sites; label uncertain links as optional or standalone.
3. Keep safety and execution boundaries explicit.
4. Link this map from the README so contributors can find it quickly.

Useful source files: `pyproject.toml`, `src/repoforge/cli.py`, `src/repoforge/forge.py`,
`src/repoforge/action_runner.py`, `src/repoforge/policy.py`, and `src/repoforge/orchestrator.py`.
