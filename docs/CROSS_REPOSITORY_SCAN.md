# Cross-repository workspace scan

RepoForge can discover local Git repositories in a workspace and use the existing
Megazord capability-complementarity engine to rank possible integrations.

## Run

```powershell
repoforge-cross-scan "C:\Users\satvik\Projects" --max-repositories 30 --max-depth 3 --top 10
```

The command prints a JSON report. It does not clone repositories, execute source
code, run tests, call model providers, or modify repository files.

## Discovery rules

- A repository is identified by a `.git` directory or worktree `.git` file.
- Symlinked directories and common generated/dependency directories are skipped.
- Once a repository root is found, traversal does not descend into it; nested
  submodules are therefore not counted as independent workspace projects.
- Defaults are bounded to 30 repositories and three directory levels.
- If the repository limit is exceeded, the report marks the scan as truncated.
  Increase the limit and rerun rather than treating a partial result as complete.

## Interpretation

Megazord uses repository metadata, inferred capabilities and shared languages to
produce integration hypotheses. A fit score is a ranking heuristic, not a
compatibility probability. Every proposed integration still requires review of
source code, API contracts, dependency versions, data ownership, security
boundaries and licence compatibility.

The first version is local-workspace discovery. It does not authenticate to
GitHub or modify remote repositories. Remote repository registry and access
broker integration are separate future work.
