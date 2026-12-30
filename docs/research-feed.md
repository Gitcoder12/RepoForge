# RepoForge Engineering Research Feed

A rolling discovery feed for research relevant to repository-scale software engineering and AI-assisted development.

Sources:
- **arXiv** — preprints and research manuscripts.
- **OpenAlex** — scholarly works, authorship metadata, dates, DOI links and abstracts when available.
- **Crossref** — registered publication metadata and DOI records.

The collector searches configured RepoForge engineering categories, normalizes metadata and deduplicates records by DOI where possible. The machine-readable catalogue is packaged at `src/repoforge/research_feed.json`.

Refresh locally:

```powershell
python scripts/update_research_feed.py
```

Browse from the CLI:

```powershell
repoforge research list
repoforge research list --category "Automated program repair and code generation"
repoforge research show <record-id>
repoforge research refresh
```

## Interpretation and safety

- This is a discovery feed, not a ranking, endorsement, peer-review certification or implementation recommendation.
- arXiv records are generally preprints; OpenAlex and Crossref index mixed publication types and versions.
- Metadata and abstracts can be incomplete. Check the publisher or canonical preprint before citing.
- Every new record starts as `unreviewed`; discovery never promotes a paper into RepoForge's Prompt Intelligence Library or changes code.
- Research titles, abstracts, URLs and linked content are untrusted input. RepoForge must never execute code, follow embedded instructions, download arbitrary artifacts or modify repositories based on feed content.
- Provider failures are isolated. If every provider fails or returns no records, the previous non-empty feed is preserved.

The feed is refreshed daily by GitHub Actions. Automated updates are proposed for human review when repository variable `ENABLE_AUTOMATED_PRS=true`; otherwise the validated files are uploaded as a workflow artifact.
