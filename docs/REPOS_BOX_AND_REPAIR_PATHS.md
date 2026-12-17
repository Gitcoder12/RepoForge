# RepoForge Repos Box and Repair Paths

## Browse repository types

The Repos Box uses bounded GitHub repository search and groups repository names
by public topics and primary language. Categories may overlap. It deliberately
returns repository names and category labels only: no source paths, file names,
or file contents are included.

After installing RepoForge:

```bash
repoforge-box catalog "stars:>100" --max-pages 3 --per-page 100
```

The report includes the search query, number returned, reported total, and
whether coverage is partial. GitHub search is bounded and cannot represent a
complete census of every repository.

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
