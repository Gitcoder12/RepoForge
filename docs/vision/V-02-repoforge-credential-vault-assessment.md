# V-02 — RepoForge Credential Vault Assessment

**Assessment date:** 2026-12-31  
**Scope:** Read-only inspection of the current RepoForge default branch. This is a code-level assessment, not a penetration test or proof of host configuration.

## Decision

**Wrap and adapt; do not reuse the current implementation unchanged in ARK.**

RepoForge has a useful OS-keyring implementation and a provider-factory integration, but its service namespace and provider assumptions are RepoForge-specific. ARK should own a thin credential interface with an ARK-specific namespace and provider policy. It may reuse the security checks/patterns after tests confirm compatibility; it should not share the same service namespace or silently couple ARK to RepoForge internals.

## Security properties observed in code

| Property | Evidence in implementation | Assessment |
|---|---|---|
| OS-backed storage | `src/repoforge/credentials.py` calls Python `keyring` | Secrets are delegated to the OS credential backend; RepoForge does not implement its own encryption. |
| Backend allowlist | Accepts only module names `keyring.backends.Windows`, `keyring.backends.macOS`, and `keyring.backends.SecretService`, and requires positive backend priority | Plaintext and third-party file backends are rejected by module identity. |
| No file-based secret persistence | CredentialStore only calls keyring set/get/delete methods | No credential file or JSON persistence is implemented in this class. |
| Provider-name validation | Lowercase normalized names matching `^[a-z0-9][a-z0-9_-]{0,63}$` | Blocks path-like and malformed provider identifiers. |
| Empty-token rejection | `set` rejects non-string and whitespace-only tokens; trims stored token | Prevents empty values. |
| Error handling | Backend exceptions are wrapped in `CredentialStoreError` with generic messages | Avoids returning backend exception details through the public error text. |
| CLI integration | `repoforge credentials set/get/remove` uses CredentialStore | User-facing credential operations are available; CLI output should still be reviewed for accidental secret echo before ARK reuse. |
| Provider resolution | ProviderFactory checks environment first, then keyring for built-in providers | Explicit provider selection; missing credentials raise configuration errors rather than switching to mock output. |
| Custom providers | Custom remote providers require dedicated environment-variable names; keyring lookup is limited to built-in provider names | Custom provider secrets are not currently stored through CredentialStore. |
| Secret logging | CredentialStore contains no logging calls and provider status reports booleans, not token values | No direct secret logging found in inspected paths; this is not a whole-program guarantee. |

## Interface contract observed

Current class: `repoforge.credentials.CredentialStore`

- `CredentialStore(keyring_module: Any | None = None)` — initialize and validate the active backend.
- `set(provider: str, token: str) -> None` — validate provider and token, then store under service `repoforge`.
- `get(provider: str) -> str | None` — return a token or `None`.
- `delete(provider: str) -> bool` — return `False` if the key does not exist, otherwise delete and return `True`.
- Raises `CredentialStoreError` when a secure backend is unavailable or an operation fails; invalid provider/token input raises `ValueError`.

The keyring service name is hard-coded as `repoforge`. The provider factory uses the keyring for built-in provider definitions only, and environment variables take precedence. Local Ollama is represented as an OpenAI-compatible loopback endpoint with a non-secret placeholder. The current factory constructs an OpenAI-compatible adapter; it is not evidence of a native Anthropic adapter.

## Existing test coverage observed

`tests/test_credentials.py` covers:
- set/get/delete round trip;
- rejection of a zero-priority backend;
- rejection of a positive-priority plaintext/file backend;
- wrapping a locked-backend read error;
- invalid provider names;
- empty token rejection.

These are unit tests using a fake keyring. They do not prove that Windows Credential Manager, macOS Keychain or Linux Secret Service is configured correctly on a real host.

## Gaps and caveats

1. Backend validation depends on exact Python module names; a secure alternative backend or future keyring package layout may be rejected.
2. The service namespace is fixed to `repoforge`, so ARK must not write into it by default.
3. The current provider factory is centered on OpenAI-compatible APIs; native Anthropic request/response semantics need a separate adapter or a verified compatibility layer.
4. Environment variables take precedence over keyring values. ARK should explicitly document and test its own precedence policy.
5. The inspected tests use a fake backend; no real OS keyring integration was verified in this assessment.
6. This assessment does not establish resistance to compromised user accounts, compromised OS credential services, process-memory disclosure, or host-level malware.

## ARK integration recommendation

Define an ARK-owned interface (for example, `CredentialProvider`) with a configurable service namespace defaulting to `ark`, explicit provider identifiers, and operations equivalent to get/set/delete. Keep backend validation fail-closed. Build provider adapters separately:
- OpenAI: native supported API contract, pinned official endpoint.
- Anthropic: native messages API contract and explicit version/header handling.
- Local: Ollama and vLLM adapters with loopback/local endpoint policy; no credential required unless the deployment explicitly requires it.

Do not copy RepoForge's factory wholesale. Reuse only the validated keyring boundary pattern and its tests after adding namespace isolation and platform integration coverage.

## Evidence inspected

- `src/repoforge/credentials.py`
- `src/repoforge/providers/factory.py`
- `tests/test_credentials.py`
- `pyproject.toml` (optional `vault = ["keyring>=25.0"]` extra)
- `README.md` security-boundary claims

**V-02 status:** Assessment written. The recommendation is **wrap/adapt**, not unchanged reuse. This is a source inspection; real OS backend validation remains outstanding.
