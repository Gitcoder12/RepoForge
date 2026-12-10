# RepoForge GitHub Action

RepoForge can run a read-only Blacksmith repository-hygiene audit on pull requests and publish a concise report comment.

## Quick start

Add this workflow to the target repository as `.github/workflows/repoforge.yml`:

```yaml
name: RepoForge audit

on:
  pull_request:
  workflow_dispatch:

permissions:
  contents: read
  pull-requests: write

jobs:
  repoforge:
    runs-on: ubuntu-latest
    steps:
      - name: Check out pull request
        uses: actions/checkout@v4

      - name: Run RepoForge
        uses: Gitcoder12/RepoForge@main
        with:
          comment-on-pr: "true"
```

For a production workflow, pin `uses:` to a reviewed immutable commit SHA or a verified release tag instead of `@main`.

## What it does

1. Installs RepoForge from the Action revision selected by the workflow.
2. Runs `repoforge blacksmith "$GITHUB_WORKSPACE"`.
3. Writes a JSON report to the runner temporary directory.
4. On pull requests, creates or updates one report comment using a stable marker.

The action does not apply repairs, invoke model providers, run repository tests, or execute scripts from the scanned repository. It reports Blacksmith's deterministic repository-hygiene signals; the score is not a code-quality or security certification.

## Inputs

| Input | Default | Purpose |
|---|---|---|
| `github-token` | `${{ github.token }}` | Token used to publish the PR comment |
| `comment-on-pr` | `true` | Enable the PR comment |
| `python-version` | `3.12` | Python runtime |

The workflow must grant `pull-requests: write` for comment creation/update. If comments are disabled, `contents: read` is sufficient.

## Outputs

- `report-path`: temporary JSON report path on the runner.
- `report-json`: compact JSON for downstream workflow steps.

## Security notes

- Keep the action read-only. Do not add `--apply` or execute discovered test commands in this PR workflow.
- Pin the action to a reviewed commit SHA or release tag.
- Use the minimum workflow token permissions.
- Treat report text as untrusted repository-derived data.
- The Blacksmith score is a hygiene heuristic and must not be presented as a security rating.
