# Project Status — RepoForge Omega (`v4.0.0 Ability`)

**Snapshot date:** 2027-01-01  
**Package version:** `4.0.0` (`forge-scanner v0.4.0` + `cpp20-forge-kernel`)  
**Release Train:** `v1.0.0` Base → `v2.0.0` Hardened → `v3.0.0` Enlarged → **`v4.0.0` Ability** → `v5.0.0` Imagined

## Overview

RepoForge Omega `v4.0.0 Ability` introduces **Power / Speed / Defense** execution modes paired with **Full / Half / Partial** repair depths, a zero-dependency **compiled C++20 blast-radius & Shannon-entropy kernel**, the **Arsenal Model Governor** with rogue/cost circuit-breakers, and the **Safe Branch-Isolated External Repository Workspace**.

## Verified Components

| Component | Status | Notes |
|---|---|---|
| **Native C++20 Kernel (`native/forge_kernel.cpp`)** | Verified | Zero-dependency C++20 (`-O3 -Wall -Wextra -Werror`) blast-radius risk scorer & high-entropy secret scanner with deterministic Python parity fallback & Windows `.exe` support |
| **Rust Core (`forge-scanner v0.4.0`)** | Verified | Zero `unsafe`, **0 clippy pedantic warnings**, **13 Rust unit tests**, compiled JSON CLI (`scan`, `bootstrap`, `hash-tree`, `check-path`) |
| **Ability Modes + Repair Depths (`v4.0.0`)** | Verified | `src/repoforge/ability_modes.py` — `power`/`speed`/`defense` × `full`/`half`/`partial` controlling file/diff limits, spend caps, signed approvals, and branch isolation |
| **Arsenal Model Governor (`v4.0.0`)** | Verified | `src/repoforge/model_governor.py` + `repoforge governor` — enforces ARK clearance, spend ceilings, and automatic failover/quarantine on rogue or failing models |
| **Safe External Repository Workspace (`v4.0.0`)** | Verified | `src/repoforge/external_workspace.py` + `repoforge external-plan` — runs Rust `.bootstrap`, C++20 blast-radius + entropy guards, signed pre-write receipts, and 5-checkpoint `UnifiedPolicyEngine` on any external repo without mutating `main` |
| **Stages `RF-01`–`RF-09`, `V-06`–`V-08`, Policy-as-Code** | Verified | All `v1.0.0`–`v3.0.0` capabilities preserved intact |
