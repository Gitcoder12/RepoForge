# RepoForge Repository Name Catalog

The catalog is a category-first directory of repository names. It is not a
source browser and does not fetch, store, index, or display repository files.

- Categories contain repository display names only.
- A repository may appear in multiple relevant categories.
- Names are deduplicated within each category.
- Category inference uses public repository topics and primary language.
- Unknown classifications appear under `Other`.
- Results preserve query provenance and partial-coverage status.
- No file paths, source archives, clone operations or file contents are included.

The module adapts the existing bounded GitHub repository discovery function.
A CLI/UI can consume `discover_name_catalog(query, discover)` without coupling
the directory to repository scanning or repair.
