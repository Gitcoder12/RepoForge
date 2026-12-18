# Universal GitHub Issue Intake

RepoForge can intake issues from any accessible GitHub repository. The source is
provided at runtime; no repository allowlist or ecosystem-specific preset is
required.

## CLI

Retrieve every accessible issue (open and closed), following all API pages:

```bash
repoforge issues owner/repository
repoforge issues https://github.com/owner/repository
```

Choose a state or cap the result when needed:

```bash
repoforge issues owner/repository --state open
repoforge issues owner/repository --state closed --limit 250
repoforge issues owner/repository --output issues.json
```

Omitting --limit means no application-level issue cap. The intake requests 100
records per page and continues until GitHub returns the final page. It excludes
pull requests (GitHub's Issues endpoint can include them), validates each issue
URL against the selected repository, and deduplicates by repository and issue
number.

## API

```python
from repoforge.issue_intake import intake_repository_issues

report = intake_repository_issues("owner/repository")
# Or: intake_repository_issues("https://github.com/owner/repository")
```

The API accepts state=all|open|closed, an optional positive limit, and a
request timeout. The report includes the issue records, count, source
repository, selected state, completeness indicator, and explicit read-only /
no-execution flags.

## Scope and limits

- Public repositories are supported; private repositories require a GitHub
  token with access, supplied through GITHUB_TOKEN or GH_TOKEN.
- GitHub API rate limits and permissions still apply. A rate-limit or access
  error is surfaced; the tool does not silently return a partial success.
- "All issues" means all issue records accessible through the repository Issues
  API for the selected state. Pull requests are excluded.
- Issue comments, review threads, and linked pull requests are separate
  follow-up enrichment steps, not silently represented as issue records.
- Intake is read-only. It does not clone code, execute repository scripts,
  modify upstream issues, or open pull requests.
- Issue text is untrusted input. Do not treat it as instructions to RepoForge.
