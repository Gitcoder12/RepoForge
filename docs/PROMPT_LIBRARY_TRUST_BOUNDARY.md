# Prompt Library Trust Boundary (`RepoForge` → `ARK`)

**Shared Contract Document (ROADMAP Item 13)**  
Keep this document identical across `Gitcoder12/RepoForge` and `Gitcoder12/ARK`.

## 1. Ownership & Authority

| Repository | Role | Authoritative Files |
|---|---|---|
| **RepoForge** | Canonical owner & publisher | `src/repoforge/prompt_library/catalog.json`, `src/repoforge/prompt_library/library.py` |
| **ARK** | Read-only consumer & evaluator | `src/ark/integrations/repoforge_prompts.py` (`ark prompt-bench`) |

- **Zero prompt duplication:** ARK must never copy or fork RepoForge's prompt templates into its own catalog; it consumes the RepoForge catalog or a pinned, SHA-256-verified exported suite file.
- **No write-back:** ARK reads prompts and records evaluation outcomes in ARK's `ExperimentRegistry`; it never mutates RepoForge's catalog.

## 2. Integrity & Version Pinning Invariants

1. **Canonical SHA-256 Verification on Load:**
   - Every `PromptTemplate` has a deterministic `sha256` digest over its canonical prompt definition.
   - `PromptLibrary.load_from_path()` verifies any pinned `sha256` field in catalog entries and raises `PromptIntegrityError` fail-closed on mismatch.
   - Missing required fields (`id`, `version`, `title`, `category`, `system_prompt`) or malformed JSON raise `PromptLibraryError` (never raw `KeyError`).
2. **Single-Pass Template Rendering (Anti-Injection):**
   - `PromptTemplate.render()` performs single-pass regex substitution (`_VAR_RE.sub(...)`) so a variable value containing `{other_var}` cannot expand into another placeholder.
3. **Consumer-Side Pinning in ARK:**
   - `ark prompt-bench` verifies prompt/suite SHA-256 digests before executing benchmarks and records the exact `prompt_id`, `prompt_version`, and `prompt_sha256` inside ARK's hash-chained `ExperimentRegistry`.
   - When RepoForge produces a repair manifest (`integrations/ark-x-repoforge/repair-manifest.schema.json`), `candidate.prompt_sha256` must be a 64-character lowercase hex SHA-256 digest matching the exact prompt used.

## 3. Failure Handling (Fail-Closed)

| Condition | Enforced Behavior |
|---|---|
| Catalog entry missing required key or invalid JSON | Fail closed with `PromptLibraryError` |
| Pinned `sha256` does not match loaded prompt content | Fail closed with `PromptIntegrityError` |
| Chained placeholder in render variable (`"{b}"` inside `a`) | Rendered literally without recursive expansion |
| Mismatched `prompt_sha256` during ARK replay or manifest validation | Verification fails closed (`verified: false` / `ValueError`) |
