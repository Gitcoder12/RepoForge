# RepoForge Architecture Mind Map

> **Scope:** canonical installable package under `src/repoforge/` (package version `0.6.0`).
> This map distinguishes actual CLI entry points, Forge orchestration, optional subsystems and
> standalone package modules. A module's presence does not prove that the main workflow calls it.

## 1. System mind map

```mermaid
mindmap
  root((RepoForge))
    CLI
      Forge
      Blacksmith
      Validate
      Test discovery
      Scan
      RAG server
    Forge workflow
      RepoDictionary
      Blacksmith
      Context and planning
      Optional AI provider
      ActionRunner
      PolicyEngine
      Validator
    Supporting systems
      Memory
      RAG
      Model discovery and routing
      Provider adapters
      Resource utilities
      TruthStream bridge
      Reviewer intake
    Standalone components
      Warden
      Crucible
      Megazord
      Laser
      GitManager
    Safety boundaries
      Exact path approval
      Clean working tree
      Protected branch denial
      Test execution blocked without OS isolation
```

## 2. Runtime connection map

Solid arrows below describe direct command dispatch or orchestration in the current canonical CLI/workflow.
Dashed boxes are supporting or standalone package capabilities; do not infer automatic invocation.

```mermaid
flowchart TD
    USER["User / terminal"] --> CLI["cli.py · Typer CLI"]
    CLI --> FORGE["forge.py · ForgeWorkflow"]
    CLI --> BLACKSMITH["blacksmith.py · Blacksmith command"]
    CLI --> INDEX["dictionary.py · RepoDictionary command"]
    CLI --> VALIDATOR["validator.py · Validator command"]
    CLI --> TESTS["testing.py · TestForge command"]
    CLI --> RAG["rag/server.py · RAG server command"]
    CLI --> ROUTING["Model discovery / lab / routing commands"]
    CLI --> MEGA["Megazord analysis command"]

    FORGE --> INDEX
    FORGE --> BLACKSMITH
    FORGE --> MEMORY["memory.py · repository context"]
    FORGE --> TESTS
    FORGE --> VALIDATOR
    FORGE --> ACTIONS["action_runner.py · ActionRunner"]
    ACTIONS --> POLICY["policy.py · PolicyEngine"]

    FORGE -. "only when configured / selected" .-> ORCH["orchestrator.py · AIOrchestrator"]
    ORCH --> ROUTER["model_routing.py · ModelSelector"]
    ORCH --> FACTORY["providers/factory.py"]
    FACTORY --> PROVIDERS["providers/* adapters"]

    subgraph SUPPORT["Supporting or standalone modules — not implied Forge stages"]
      WARDEN["security/warden.py"]
      CRUCIBLE["security/crucible.py"]
      RESOURCE["resource_governor.py / resources.py"]
      REVIEW["reviewer_intake.py / reviewer_store.py"]
      TRUTH["truthstream_bridge.py / truthstream_client.py"]
      RAGSTORE["rag/store.py"]
      LASER["laser.py"]
      GIT["git_manager.py"]
    end
    RAG --> RAGSTORE
```

The diagram intentionally does **not** draw CLI-to-Warden, CLI-to-Crucible,
CLI-to-resource-governor, CLI-to-reviewer-intake or CLI-to-TruthStream edges. These are package
components, but the reviewed canonical CLI does not expose those direct command/call relationships.
Likewise, standalone modules must not be described as automatic stages in every Forge run.

## 3. Main Forge execution path

The current `ForgeWorkflow.run` sequence builds or loads the repository dictionary before calling
Blacksmith inspection. The diagram reflects that order.

```mermaid
flowchart TD
    A["Request + target repository"] --> B["Load/build RepoDictionary"]
    B --> C["Blacksmith inspection"]
    C --> D["Forge context and planning"]
    D --> E{"AI proposal requested?"}
    E -- "No" --> PREVIEW["Return findings / plan (no mutation)"]
    E -- "Yes, provider selected" --> AI["AIOrchestrator + provider"]
    AI --> PARSE["Parse and constrain proposed actions"]
    PARSE --> APPLY{"apply=False?"}
    APPLY -- "Yes" --> PREVIEW
    APPLY -- "No: apply=True" --> APPROVAL["ActionRunner checks exact approved paths"]
    APPROVAL --> ALLOWED{"All policy checks pass?"}
    ALLOWED -- "No" --> BLOCKED["Blocked result + report"]
    ALLOWED -- "Yes" --> WRITE["Apply permitted file actions"]
    WRITE --> STATIC["Static validation / result"]
    PREVIEW --> REPORT["Report"]
    BLOCKED --> REPORT
    STATIC --> REPORT
```

An attempted `--apply` without approval for every exact target path is **not** a preview: it reaches
ActionRunner and is blocked by policy. A preview is the `apply=False` path.

## 4. TestForge and Validator are separate paths

```mermaid
flowchart TD
    USER["Test request"] --> WHICH{"Which component?"}
    WHICH -- "TestForge" --> DISCOVER["Discover test commands"]
    DISCOVER --> PLAN["Return test plan"]
    WHICH -- "Validator with run_tests=True" --> VALIDATE["Perform available validation checks"]
    VALIDATE --> GATE{"Verified OS-isolated runner available?"}
    GATE -- "No" --> BLOCK["Return blocked_unisolated; do not execute target code"]
    GATE -- "Yes" --> FUTURE["Future separately reviewed execution boundary"]
```

TestForge discovers and plans test commands. Validator's `run_tests=True` path does not call
`TestForge.plan()`; it returns `blocked_unisolated` when a verified OS-isolated runner is absent.
Test discovery/planning is not sandboxing. A timeout or subprocess wrapper is not isolation.

## 5. Canonical package module index

| Area | Module(s) | Responsibility / relationship |
|---|---|---|
| Entry points | `__init__.py`, `__main__.py`, `cli.py` | Package identity, module launch and registered CLI commands. |
| Main workflow | `forge.py` | Coordinates dictionary, inspection, context, planning, validation and approved actions. |
| Repository inspection | `blacksmith.py`, `repo_inventory.py`, `scan_modes.py`, `random_audit.py` | Bounded scans, inventory and audit workflows. |
| Code structure | `dictionary.py` | Structural symbol/import/dependency index; not a compiler or security verdict. |
| Mutation and policy | `action_runner.py`, `policy.py`, `target_workspace.py`, `safe_rsi.py` | Approved file actions, fail-closed policy and controlled workspace/repair support. |
| Validation and tests | `validator.py`, `testing.py` | Static validation and test discovery/planning; target test execution remains restricted. |
| AI and providers | `orchestrator.py`, `model_discovery.py`, `model_lab.py`, `model_routing.py`, `providers/*` | Optional model selection, evaluation, orchestration and provider adapters. |
| Context and retrieval | `memory.py`, `rag/server.py`, `rag/store.py` | Repository-scoped context and optional RAG service/storage. |
| Supporting / standalone | `security/*`, `resource_governor.py`, `resources.py`, `truthstream_*.py`, `reviewer_*.py`, `laser.py`, `megazord.py` | Additional package capabilities; not all are wired into the main Forge path. |
| Git utilities | `git_manager.py` | Git state utilities; do not infer automatic commits or guaranteed rollback. |

## 6. Source of truth and maintenance

When modules, CLI commands or call relationships change:

1. Verify the actual command registration, import or call site.
2. Update the relevant diagram and module index.
3. Label optional and standalone modules honestly.
4. Keep test-execution and mutation boundaries explicit.
5. Verify Mermaid rendering and README links before merge.

Useful sources: `pyproject.toml`, `src/repoforge/cli.py`, `src/repoforge/forge.py`,
`src/repoforge/action_runner.py`, `src/repoforge/policy.py`,
`src/repoforge/validator.py` and `src/repoforge/testing.py`.
