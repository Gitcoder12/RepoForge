# RepoForge Issue Campaign

## Goal and safety boundary

Issue Campaign discovers open GitHub issues across a caller-selected repository list.
When explicitly enabled, it creates or verifies a personal GitHub fork, clones only
that fork, and creates one isolated local branch/workspace per issue. The upstream
repository is a read-only source and PR target: this workflow never pushes commits
to its branches, changes issue state, closes issues, or merges pull requests.

Fork creation requires the GitHub CLI (gh) to be installed and authenticated. Public
issue discovery can work without a token, but authenticated requests are recommended
to avoid low unauthenticated API rate limits.

## Discovery

~~~powershell
repoforge campaign owner/repo another-owner/another-repo --limit 20 --output issues.json
~~~

This command only reads repository metadata and open issues. Pull requests are
filtered out. The optional output report contains issue titles, URLs, labels and
descriptions, but no credentials.

## Prepare isolated fork workspaces

~~~powershell
repoforge campaign owner/repo --prepare-forks --workspace .\.repoforge\campaigns
~~~

For every issue, RepoForge verifies that the authenticated user's fork has a
GitHub parent equal to the requested upstream repository. It clones that fork,
checks the origin remote, adds the upstream remote, creates a dedicated issue
branch and verifies a clean working tree. Existing workspaces are never reused.

## Generate repair proposals

~~~powershell
repoforge campaign owner/repo --prepare-forks --provider openai --model MODEL_NAME
~~~

This produces model proposals in isolated local fork workspaces. It does not apply
the proposed changes by default.

## Apply approved repairs

Create an approvals JSON file keyed by exact repository and issue number:

~~~json
{
  "owner/repo#17": ["src/parser.py", "tests/test_parser.py"],
  "another-owner/another-repo#42": ["src/module.py"]
}
~~~

Then run:

~~~powershell
repoforge campaign owner/repo --prepare-forks --provider openai --apply --approvals .\approvals.json
~~~

Applying requires an explicit provider, a fork workspace and exact per-issue paths.
RepoForge's existing Forge approval, validation and no-delete boundaries still apply.
No approved path means no apply.

## Tests and upstream pull requests

Repository-controlled test commands are arbitrary code execution. TestForge is not
an OS sandbox. Only use these options for repositories whose code you have reviewed
and explicitly trust.

~~~powershell
repoforge campaign owner/repo --prepare-forks --provider openai --apply --approvals .\approvals.json --run-tests --trust-tests --open-prs
~~~

Opening a PR additionally requires a successful test run. RepoForge commits only
the exact approved paths, pushes only to the origin fork after re-verifying its
identity, and opens an upstream pull request. It never merges that PR or closes
the upstream issue.

## Limitations

- This is a bounded GitHub CLI workflow, not a universal bug-fixing guarantee.
- Each issue gets its own clone and branch; large campaigns consume disk and network.
- A provider may propose no patch, a wrong patch, or a patch that fails validation.
- Public issue text is untrusted input and is framed as data in the repair request.
- Running tests is not sandboxed. Do not use test execution on arbitrary repositories.
- Some repositories require extra setup, permissions, submodules, LFS or specialized
  build infrastructure that this first version does not automate.
