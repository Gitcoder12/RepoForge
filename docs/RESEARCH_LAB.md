# RepoForge Engineering Lab

**Status:** Research and engineering operating procedure  
**Applies to:** scanners, analyzers, planners, providers, action runners, validators, Git workflows and reports

RepoForge is a laboratory for repository engineering automation. Every automated change must be inspectable, bounded, validated and reversible where possible. A successful demo on one repository is not proof that the workflow is safe on arbitrary repositories.

## Lab principles

1. **Read before write:** record the target repository state before proposing changes.
2. **Approval is explicit:** document the exact paths and actions approved for mutation.
3. **Validation is evidence:** capture commands, exit codes, test output and post-change diffs.
4. **Failures stay visible:** record invalid proposals, failed tests, rollback events and unsupported repository structures.
5. **Breakthroughs are measured:** quantify improvements against a recorded baseline.
6. **Untrusted code is untrusted:** test execution is not OS-sandboxed; do not execute untrusted repository tests.
7. **No invented success:** example output, a generated plan or a clean lint run does not prove end-to-end correctness.

## Required workflow

1. Record target repository URL/path, commit SHA and working-tree status.
2. Classify the operation: read-only analysis, proposal, approved mutation, or test execution.
3. Record the hypothesis and acceptance criteria.
4. Preserve scanner findings and proposed file list.
5. Require explicit approval for each path to be modified.
6. Capture before/after diff, validation commands and exit codes.
7. Record failures in [FAILURE_REGISTER.md](FAILURE_REGISTER.md).
8. Record validated improvements in [BREAKTHROUGH_LOG.md](BREAKTHROUGH_LOG.md).
9. Update [MODULE_CATALOG.md](MODULE_CATALOG.md) when module behaviour or boundaries change.
10. Link evidence from the PR and experiment record.

## Evidence labels

| Label | Meaning |
|---|---|
| **Proposed** | Design only |
| **Implemented** | Code exists |
| **Tested** | Named test passed on a recorded commit |
| **Demonstrated** | End-to-end run completed on a named repository and environment |
| **Replicated** | Independent run reproduced the result |
| **Known limitation** | Documented boundary or incomplete capability |
| **Unknown** | Evidence missing or inconclusive |

## Minimum run metadata

- RepoForge commit SHA and target repository commit SHA
- Operating system, Python and dependency versions
- Exact command and configuration
- Provider/model/revision and cost, if a model endpoint was used
- Read-only vs write-enabled mode
- Approved paths and approval identity reference (never secrets)
- Before/after Git status and diff
- Validation commands, exit codes and complete relevant output
- Rollback result and artifact paths
- Limitations and reviewer

## Security and recovery

Do not run target-repository tests from untrusted repositories: TestForge/Forge test execution is not an OS sandbox. Prefer metadata-only inspection until trust is established. Use a disposable clone or clean branch for mutation experiments. Never store API keys, tokens or private repository content in public lab records.

## Related records

- [Module catalog](MODULE_CATALOG.md)
- [Failure register](FAILURE_REGISTER.md)
- [Breakthrough log](BREAKTHROUGH_LOG.md)
- [Experiment record template](EXPERIMENT_RECORD_TEMPLATE.md)
