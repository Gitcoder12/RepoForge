# RepoForge in 5 minutes

RepoForge helps you **inspect a software project and understand its structure and basic health**. Start with read-only commands. You choose when to run a target project's tests or apply changes.

## The easiest first run

You need Python 3.10 or newer and Git.

### 1. Download RepoForge

```bash
git clone https://github.com/Gitcoder12/RepoForge.git
cd RepoForge
```

### 2. Install it

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### 3. Ask RepoForge for help

```bash
repoforge --help
repoforge version
```

### 4. Inspect a project

Use the path to a project folder on your computer:

```bash
repoforge blacksmith .
```

This prints a repository health report and previews safe, create-only suggestions. It does not apply repairs by default.

### 5. Build a code map

```bash
repoforge index . --output repo-map.json
```

The JSON file is a searchable-style inventory of supported source files, symbols, imports, and local dependency edges. Keep it local if the repository contains private code.

## What do the words mean?

- **Repository:** a project folder tracked by Git.
- **Index:** a structured map of source files and relationships.
- **Blacksmith:** a repository inspection and limited repair-preview command.
- **Dry run:** show what would happen without changing project files.
- **Approval:** an explicit decision to allow a change or run a command.

## Important safety choices

- `repoforge validate .` performs static validation; target tests are not run unless you add `--run-tests`.
- `repoforge test .` previews detected test commands. Adding `--execute` runs repository-controlled code. Only do this for projects you trust.
- `repoforge blacksmith .` is a preview by default. Do not add `--apply` until you have reviewed the proposed changes and have a backup or clean Git state.
- Model-provider commands may require credentials and can send prompts to an external provider. The first-run path above does not need API keys or paid services.

## If something goes wrong

- `repoforge: command not found`: activate `.venv`, then run `pip install -e ".[dev]"` again.
- Need command examples: use `repoforge --help` or `repoforge COMMAND --help`.
- Unsure whether a command changes files: start with its help text and preview mode. Never assume a command is read-only unless its help says so.

## Next steps

1. Run `repoforge blacksmith .`.
2. Run `repoforge index . --output repo-map.json`.
3. Inspect the JSON and generated report.
4. Run `pytest -q` to check RepoForge itself.
5. Read [START_HERE.md](../START_HERE.md) if present, then explore the source.
