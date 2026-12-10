# RepoKit Exchange Protocol v1

**Purpose:** exchange small, reviewable engineering kits between ARK, RepoForge, LangFix and compatible repositories without copying whole repositories or silently importing behaviour.

## 1. The unit of exchange

A RepoKit is a versioned folder containing:
- `kit.yaml` — identity, version, purpose, compatibility, inputs, outputs and risk class.
- `README.md` — plain-language use and limitations.
- `files/` — the actual reusable templates, rules, fixtures or adapters.
- `tests/` — contract tests and expected outcomes.
- `evidence/` — provenance, test results and known limitations.

A kit is a proposal until the receiving repository validates and accepts it.

## 2. Required manifest fields

```yaml
schema: repokit/v1
id: org.project.capability
version: 1.0.0
summary: One-sentence purpose
source:
  repository: https://github.com/OWNER/REPO
  revision: FULL_COMMIT_SHA
compatibility:
  languages: []
  platforms: []
  minimum_versions: {}
interfaces:
  inputs: []
  outputs: []
risk:
  class: informational # informational | read_only | mutation | execution | safety_critical
  permissions: []
  network: false
  executes_target_code: false
safety:
  default_mode: preview
  requires_human_approval: true
  stop_conditions: []
validation:
  commands: []
  expected: []
evidence:
  report: evidence/REPORT.md
  limitations: []
```

## 3. Import lifecycle

1. **Discover:** catalogue the kit and its exact source revision.
2. **Inspect:** read every file, manifest, licence and dependency.
3. **Map:** resolve target paths, interfaces, language and version compatibility.
4. **Simulate:** show a proposed integration plan; do not mutate.
5. **Validate:** run kit contract tests in an isolated checkout. Treat target-repository tests as untrusted code.
6. **Approve:** a human approves exact files, commands, permissions and risk.
7. **Apply:** use the receiving repository's guarded write path.
8. **Verify:** run post-change checks and record before/after evidence.
9. **Revoke:** disable or remove the kit integration if evidence degrades.

No step may be skipped by a model-generated instruction.

## 4. Trust and stop rules

- Unknown provenance, incompatible licence, missing tests, checksum mismatch, undeclared network access or unexpected files => **BLOCK**.
- Any model may raise a structured **WARN** or **STOP**. A STOP immediately pauses the operation pending review.
- A warning is not silently overridden by another model. The policy gate records the warning, asks for resolution and defaults to BLOCK for mutation, execution or safety-critical kits.
- Models can recommend; they cannot approve their own changes, waive policy or mark their own kit trusted.
- No automatic execution of imported code. No secrets in kits. No hidden post-install hooks.
- A kit cannot expand its permissions during installation.

## 5. Inter-repository boundaries

The source repository owns its kit release. The receiving repository owns its integration decision. ARK evaluates behaviour and evidence; RepoForge inventories, plans and validates repository changes; LangFix supplies language-aware inspection/repair proposals. Shared contracts live here, while each repository retains its own tests and policy.

## 6. Minimum acceptance record

Record kit ID/version, source commit, receiving commit, reviewer, approved paths, permissions, validation commands, test totals, warnings, outcome and rollback/revocation reference.

**Compatibility rule:** unknown fields are preserved for forward compatibility but never interpreted as permissions. Unknown schema versions are rejected.
