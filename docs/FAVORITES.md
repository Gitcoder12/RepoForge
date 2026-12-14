# Favourites Library

RepoForge can keep a local, persistent list of favourite model endpoints and repositories.

## CLI

```bash
repoforge favorite add model openai:gpt-6 --label "Primary coding model" --tag coding
repoforge favorite add repo https://github.com/Gitcoder12/ARK --label ARK --tag own
repoforge favorite list
repoforge favorite list --kind model
repoforge favorite list --tag coding
repoforge favorite remove model openai:gpt-6
```

Adding the same kind and target again updates its label, note, and tags. Model identifiers are plain references such as `provider:model`; no provider is called, no credentials are stored, and favourites do not change routing. Repository targets can be Git URLs or local path references; the feature does not clone, scan, or modify them.

## Storage and safety

Data is stored outside repositories in the user data directory:
- Windows: `%LOCALAPPDATA%\\RepoForge\\favorites\\favorites.json`
- macOS/Linux: `$XDG_DATA_HOME/repoforge/favorites/favorites.json` (or `~/.local/share/repoforge/favorites/favorites.json`)

Set `REPOFORGE_HOME` to choose a different base directory. Writes are atomic, bounded, and use restrictive file permissions where supported. The store contains identifiers, optional labels, notes, and tags only—never API keys or tokens.
