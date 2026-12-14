# Forge Diff Preview

`repoforge.diff_preview.preview_actions` builds unified diffs for proposed create, modify and delete actions without writing files.

## Contract
- Read-only: the function never applies a change.
- Rejects absolute, drive-qualified, traversal and symlink targets.
- Requires existing files for modify/delete and absent targets for create.
- Marks deletion and policy-sensitive paths high risk.
- Every preview explicitly states that approval is required and that no mutation occurred.

## Limitations
This MVP previews text files decoded as UTF-8. Binary files, rename detection, semantic dependency analysis and automatic rollback are not supported. A preview is not authorization to apply; use the existing ActionRunner and PolicyEngine approval gates for any later mutation.
