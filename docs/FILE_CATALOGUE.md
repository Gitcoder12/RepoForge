# File Catalogue and Work Map

The catalogue is the front door to the repository: what a file is for, who owns its contract, what depends on it, how it is validated and whether it is safe to change.

## Catalogue record

Every maintained area should have a record with:

| Field | Meaning |
|---|---|
| Path / pattern | Exact file or bounded file family |
| Role | One plain-language sentence |
| Layer | interface, core, adapter, policy, data, test, docs, tooling |
| Inputs / outputs | Data and side effects |
| Dependencies | Internal and external dependencies |
| Owner | Maintainer or owning module |
| Risk | read-only, mutation, execution, safety-critical |
| Tests | Exact test paths and commands |
| Status | active, legacy, experimental, deprecated |
| Kit export | RepoKit ID/version, or none |

## Rules

1. Canonical source is identified explicitly; duplicate and legacy trees are marked, not silently treated as equivalent.
2. Every new module gets a catalogue entry and at least one contract test.
3. Every mutation or execution path lists its approval boundary and side effects.
4. Catalogue generation is deterministic and records the commit SHA and timestamp.
5. Generated catalogues are evidence snapshots, not claims that every file is understood.
6. No secrets, tokens, private source contents or personal data are exported.
7. Catalogue changes are reviewed alongside the code they describe.

## Repository work map

- **Start:** README, START_HERE and beginner guide.
- **Core:** canonical installable package only.
- **Adapters:** language/model/provider boundaries.
- **Policy:** permissions, approval, stop and rollback contracts.
- **Tests:** contract, regression, integration and stress tests.
- **Evidence:** machine-readable run records and human-readable reports.
- **Kits:** versioned reusable components exchanged through RepoKit v1.
- **Legacy:** retained until import/use audit proves safe removal.

## Completion rule

A task is complete only when its changed files are catalogued, relevant tests have run against the exact commit, evidence is retained, and limitations are stated. A checklist item or green badge alone is not proof.
