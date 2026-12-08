# Universal Repository + Model Box

## Purpose

RepoForge owns the cross-project inventory and repair-workspace lifecycle. ARK consumes
model metadata and contributes measured reliability evidence; it does not invent model
capabilities or treat a provider catalogue as a safety evaluation.

The shared ARK × RepoForge protocol, schemas, and compatibility notes live in
[`integrations/ark-x-repoforge/`](../integrations/ark-x-repoforge/). Keep all files
specific to this integration in that folder in both repositories.

## Inventory domains

- **Repositories:** canonical Git URL, owner, visibility, default branch, fork parent,
  archived state, detected languages, topics, last indexed commit, and issue/PR counts.
- **Models:** provider, canonical model ID, display name, modalities, context window,
  supported endpoints, discovery source, last-seen timestamp, and availability state.
- **Evidence:** benchmark provenance, exact model/repository versions, test coverage,
  latency and reliability measurements, and explicit unknown/unverified fields.
- **User collections:** favourites, labels, tags, and notes remain local user data.

## Source and trust rules

1. GitHub repository search and authenticated repository listing are separate sources.
   Record which source produced each record; never claim a global exhaustive inventory.
2. Model discovery is metadata-only. A discovered model is **not** installed, available,
   enabled, trusted, or approved merely because it appears in a catalogue.
3. Provider credentials are never stored in inventory records. Availability checks must
   be opt-in, bounded, and avoid sending repository source to providers.
4. Deduplicate repositories by canonical URL/host + owner + name, and models by
   provider + canonical model ID. Preserve aliases and discovery provenance.
5. Paginate until the source says complete; expose partial/inaccessible results and
   timestamps instead of presenting a partial search as "all repositories/models".

## Repos Box implementation

CLI examples:

```bash
repoforge repos "language:python" --max-pages 3
repoforge models
repoforge models --refresh
```

The current RepoForge branch exposes both inventories through `repoforge repos QUERY`
and `repoforge models` (use `--refresh` to fetch public model catalogues). It includes
`src/repoforge/repo_inventory.py` with bounded,
read-only GitHub Search API discovery, canonical owner/name deduplication, source
provenance, explicit partial-result reporting, operator-state preservation, and
atomic local metadata persistence. The access token is read from an explicit argument
or `GITHUB_TOKEN` and is never written to inventory records. Discovery does not clone,
execute, or mutate repositories.

The API search is bounded to at most 10 pages of at most 100 records each. A result
includes the reported total, pages fetched, and a `partial` flag. It is not a claim
that every GitHub repository has been indexed. The first test suite covers parsing,
canonical identity, state preservation, bounds, and persistence; live API pagination
and rate-limit behaviour still require integration tests.

## Models Box implementation

RepoForge already contains the model discovery, registry merge, model selector,
Model Lab, Laser, and explicit provider failover paths. Public catalog discovery
currently reads OpenRouter and a bounded Hugging Face listing. Model selection
requires empirical task benchmarks; catalog discovery alone never qualifies a model.
ARK's current Models Box separately discovers local Ollama models and stores
evidence-backed stress-audit records. Hosted provider catalogue entries are not
ARK safety verdicts.

## Repair branch invariant — mandatory

**No target's original/default branch may be modified.** This applies to owned,
third-party, forked, archived, and organization repositories.

- Every mutation must run on a dedicated `repoforge/repair/<task>` branch.
- Create the branch from the verified remote default branch (or an explicitly supplied,
  verified base ref); never reset, clean, force-push, or overwrite a target branch.
- A dirty checkout, detached HEAD, unknown base, or pre-existing repair branch fails closed.
- The canonical ActionRunner policy rejects every write outside the dedicated namespace.
- Tests execute only after the workspace has been isolated; untrusted code is not made
  safe merely by using a branch. Use a disposable container/VM for untrusted test execution.
- Produce a diff, test report, and provenance record. Open a draft PR for human review.
  No automatic merge, direct push to the original branch, or automatic PR approval.

## Local branch helper

```python
from repoforge.target_workspace import create_repair_branch

branch = create_repair_branch("../target-repo", "issue-42", base_ref="origin/main")
print(branch)
```

The helper refuses dirty worktrees and creates a new branch without changing tracked
source files. Configure `origin/HEAD` or pass an explicitly verified `base_ref`.
The helper does not clone, fetch, push, run tests, or open PRs.

## Phased implementation

1. Repository inventory: authenticated accessible repos + public search adapters,
   pagination, provenance, canonical deduplication, cache and refresh.
2. Model inventory: merge the existing provider/model catalog and favourites; keep
   discovered, installed, reachable, enabled, and approved as distinct states.
3. Matching: task requirements → candidate models, with measured evidence and unknowns.
4. Repair orchestration: clone/fork → isolated branch → inspect → propose → approve
   exact paths → validate → diff → draft PR.
5. Results centre: record commit SHAs, branch, model/provider, prompt/config hashes,
   tests, failures, duration, and PR URL.

## Current scope of this change

The repair-branch namespace gate and local branch helper are implemented on this
feature branch. The universal inventory UI, full provider adapters, end-to-end
clone/fork orchestration, isolated execution sandbox, and automatic PR workflow are
not claimed complete. The ARK × RepoForge directory currently defines a shared
contract foundation, not a live runtime bridge.
