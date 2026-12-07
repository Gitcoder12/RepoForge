# RepoForge Laser Engine

Laser is an execution-layer primitive built on the existing performance-first
ModelSelector. It does not replace model routing or ProviderFactory.

## Contract

- The caller supplies candidates already ranked and qualified by benchmark routing.
  Laser preserves that order and never invents a model winner.
- Context-window and output-token limits must be explicitly configured from trusted
  provider/model metadata. Unknown limits must remain unknown.
- Inject a provider tokenizer for exact accounting. The default character estimator
  is approximate and must never be described as provider-exact.
- Truncated output continues from the saved conversation state with a bounded limit.
- An explicit context-limit rejection may move to the next supplied qualified model.
- Authentication, quota, network and unknown failures stop visibly. No hidden retries,
  mock fallback, implicit provider switch or spend-based routing occurs.
- Checkpoints capture task ID, model identity, transcript, partial output and status.
- Laser generates text only. It does not apply patches, execute repository code, commit,
  or bypass ActionRunner approval and validation.

## Integration

Provide an invoker adapter that maps a ModelSelection to an explicitly registered
provider. Pass candidates ranked by the existing routing layer and verified model
limits. Use a durable checkpoint writer for process-restart recovery; the callback
interface alone does not claim durable storage.

## Safety boundary

A checkpoint is not permission to replay repository mutations. Before resuming any
write operation, the execution layer must reconcile current repository state.
Generated output remains untrusted until independently validated.
