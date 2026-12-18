# LangFix Integration Contract

LangFix is the language-aware inspection and repair proposal layer. RepoForge owns repository inventory, planning, approval, validation and change application. ARK can evaluate agent/tool behaviour and preserve safety evidence.

## Intended pipeline

Repository inventory → language detection → LangFix adapter selection → diagnostics → proposed patch → RepoForge policy/approval → isolated validation → explicit apply → post-check → evidence record.

## Language adapter contract

Each adapter declares:
- language and supported file suffixes
- detector confidence and ambiguity handling
- parser/validator identity and version
- whether analysis is lexical, AST-based or compiler-backed
- diagnostics with file, range, rule, severity and evidence
- repair proposal as a diff (never direct write)
- required commands, dependencies, network needs and execution risk
- known unsupported syntax and false-positive limitations

Ambiguous extensions (for example, shared suffixes) must produce an ambiguity result, not a guessed language. Missing validators must be reported as unavailable; never silently claim validation passed.

## Safety

- Preview-only by default. LangFix never writes files directly.
- Every patch is path-scoped and diff-reviewed.
- No formatter, compiler, linter, build script or project test is run on an untrusted checkout without explicit execution approval and isolation appropriate to the threat model.
- A model warning or adapter STOP pauses the pipeline.
- Repair acceptance requires baseline and post-change checks; failures remain in the evidence record.
- External repositories are cloned into disposable workspaces and treated as untrusted input.

## Cross-repository kits

Language adapters, rules and fixtures may be packaged as RepoKit v1. Receiving repositories validate compatibility, licence, provenance, tests and declared permissions before use. A kit never installs hooks or expands permissions implicitly.
