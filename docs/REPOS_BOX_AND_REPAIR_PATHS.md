# RepoForge Repos Box and Repair Paths

## Browse repository types

The Repos Box searches GitHub globally (not the connected user account) and groups public repository names
by public topics and primary language. By default it excludes the connected owner (`Gitcoder12`), all private repositories, and archived repositories. Use `--exclude-owner` to exclude additional owners. Categories may overlap. It deliberately
returns repository names and category labels only: no source paths, file names,
or file contents are included.

After installing RepoForge:

```bash
repoforge-box catalog "stars:>0 is:public archived:false" --max-pages 10 --per-page 100
```

The report includes the search query, number returned, reported total, and
whether coverage is partial. GitHub Search API results are capped at 1,000 matches per query and subject to rate limits. This is a broad global discovery box, not a complete census of every repository ever created. Change the query to explore languages, topics, stars, and other GitHub qualifiers.

## Preview a repair path for a chosen repository

Read-only inspection without a model:

```bash
repoforge-box repair-plan ./path/to/repository "Fix failing tests and improve input validation"
```

Generate a proposed patch with a configured provider:

```bash
repoforge-box repair-plan ./path/to/repository "Fix failing tests and improve input validation" --provider ollama --model qwen2.5-coder:7b
```

The report shows the exact repository-relative paths, operation type, unified
diff where it can be read safely, the requested repair rationale, and the
validation plan. It does not modify the target repository. Use the existing
`repoforge forge` workflow for explicit path approval and application.

Target test execution is not an OS-isolated sandbox in this version. Run tests
only for trusted repositories in an appropriately isolated environment.
