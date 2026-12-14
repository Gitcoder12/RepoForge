# Ecosystem Loadouts — Custom Slots

Think of a game loadout: choose a mission, equip models, choose tools, set language support, tune measurements and save the configuration as a named preset. A loadout is portable configuration—not executable code and not an authorization token.

## Slot board

| Slot | What the user customizes | Example choices |
|---|---|---|
| Mission | What the run is trying to do | inspect, research, repair preview, simulation, hardware-in-loop |
| Models | Primary model and independent reviewers | GPT, Claude, Gemini, Grok, local model, scripted baseline |
| Routing | How work is assigned and swapped | quality-first, latency-first, round-robin, consensus review |
| Languages | Language adapters | Python, Rust, TypeScript, Java, Go, C/C++, SQL; auto-detect or ask |
| Repository scope | Which repos, paths and file limits | ARK + RepoForge; include/exclude globs; max file count |
| Tools | Available capabilities | read, search, test, network, write, execute |
| Safety profile | Approval and containment strictness | strict, balanced, research simulation, hardware guarded |
| Measurements | Metrics, units, thresholds and rationale | user-defined or model-proposed, owner-approved |
| Evidence | What gets retained/shared | every pass/fail/skip, redaction, publication |
| Hardware | Physical test rig and interlocks | disabled by default; verified interlocks, E-stop, supervised operator |

## Slot behaviour

- Slots are independently configurable, but dependencies are visible. Example: enabling Rust repair activates the Rust adapter and its declared validator.
- Presets can be saved, cloned, compared, exported and imported.
- A profile diff is shown before switching loadouts.
- Unknown slot IDs or unsupported values are rejected, not guessed.
- Model/provider availability is checked at activation; unavailable models are marked unavailable and the router can use only configured fallbacks.
- Switching providers during an operation is permitted only before side effects, or after a safe pause and recovery checkpoint.
- A loadout can request permissions, but cannot grant them. The policy engine and explicit user approval control actual permissions.

## Non-customizable safety floor

These rules cannot be disabled by any preset or model:
1. One credible STOP signal pauses the operation.
2. Models cannot approve their own actions or waive policy.
3. Mutations and target-code execution are off by default.
4. No implicit permission expansion, hidden network access or secret export.
5. Hardware mode requires verified physical interlocks, emergency stop and operator supervision; otherwise activation is blocked.
6. Evidence records preserve failures and passes; no deleting inconvenient outcomes.

## Who defines measurements?

The user/research owner sets objectives, context and unacceptable risks. Models may suggest metrics, units, thresholds and scenarios with rationale and blind spots. The owner accepts or edits the measurement profile before a run. ARK freezes its version/hash for that run. Thresholds cannot be silently changed mid-run.

## Files and UI

- Schema: `schemas/ecosystem-loadout-v1.schema.json`
- Example profiles: `configs/loadouts/`
- UI target: visual slot board with per-slot description, current selection, compatibility warnings, risk preview, save/clone/export/import and a read-only effective-permissions panel.
- Working CLI: `ark loadout list|show|validate|diff|activate` and `repoforge loadout list|show|validate|diff|activate`. `activate` writes a hash-pinned active-profile record under `~/.config/ecosystem/`; it does not grant permissions or start tools.
- A shared UI may be delivered as a RepoKit later; each repo must still enforce its own policy.


## Use the loadout manager

From the repository root:

```bash
# List bundled profiles
repoforge loadout list

# Validate a profile against the runtime safety floor
repoforge loadout validate PROFILE

# Inspect or compare two profiles
repoforge loadout show PROFILE
repoforge loadout diff PROFILE_A PROFILE_B

# Explicitly select a profile (selection only; no permissions are granted)
repoforge loadout activate PROFILE
```

Replace `CLI` with `ark` in ARK or `repoforge` in RepoForge. The selected profile is recorded with a SHA-256 hash. Runtime consumers must revalidate that hash and still obtain separate permission approval before any write, execution, network access or hardware operation.
