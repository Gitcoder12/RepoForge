# DependencyBox

DependencyBox is RepoForge's shared **download cache** for Python packages.

## What it does

- Routes pip downloads through one user-level cache shared by target repositories.
- Reuses compatible cached wheels and archives on later installs.
- Installs packages into the target repository's existing `.venv` or `venv`.
- Refuses to install into global Python or into a repository without a local virtual environment.
- Does not rewrite requirements files, upgrade packages implicitly, or share mutable `site-packages`.

The cache stores downloaded artifacts; each repository still owns its installed dependency set. Pip decides whether a cached artifact is compatible with the current interpreter, platform, and requirement.

## Commands

```bash
# Resolve dependencies without changing the environment
repoforge deps install ./ARK --dry-run

# Install requirements.txt into ARK/.venv using the shared cache
repoforge deps install ./ARK

# Use a different requirements file inside the target repository
repoforge deps install ./RepoForge --requirements requirements-dev.txt

# Inspect the shared cache
repoforge deps status

# Purge downloaded artifacts (does not uninstall packages)
repoforge deps clean --confirm
```

Create a target environment before installing:

```bash
python -m venv .venv
```

## Cache location

- Windows: `%LOCALAPPDATA%/RepoForge/DependencyBox/pip`
- macOS/Linux: `$XDG_CACHE_HOME/repoforge/dependency-box/pip`, or `~/.cache/repoforge/dependency-box/pip`

## Safety boundaries

- No global Python installation.
- No shared virtual environments.
- No automatic dependency upgrades or requirements-file edits.
- Requirements files must be regular files inside the target repository.
- Installation executes the target environment's pip and package build hooks. Only use it with repositories and dependencies you trust.
- Cache purge requires `--confirm`; it never deletes installed environments.
