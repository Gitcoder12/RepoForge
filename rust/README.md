# RepoForge Rust Core

This workspace adds a native, read-only repository inventory engine alongside the existing Python toolkit.

## Current scope

- Recursive repository traversal with configurable symlink handling.
- Pruning of common generated and dependency directories.
- File inventory, byte counts, language counts, and line counts.
- Build-manifest discovery, including Cargo.toml.
- Maximum file-size limit for content reads.
- No project-code execution and no repository mutation.
- Unit tests for inventory, ignored directories, size limits, and missing roots.

## Build and test

```bash
cargo fmt --all -- --check
cargo test --workspace
cargo clippy --workspace --all-targets -- -D warnings
```

## Integration policy

The existing Python RepoScanner remains the compatibility reference during this first stage. This Rust scanner is independently testable and read-only; it is not silently substituted into production workflows yet. A later adapter must compare file counts, language classification, ignored paths, size limits, and error handling before becoming selectable.

Mutation, approval, checkpoint, and rollback authority remain in the existing RepoForge safety pipeline. This scanner does not write files or execute build scripts.
