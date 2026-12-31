"""RepoHistory (RF-07.1) — Verified Solved-Repository Repair Cache & Lookup Registry.

Stores tamper-evident, secret-redacted records of verified repository fixes so
other developers or agents hitting the same repo/defect can immediately look up
known-good surgical repairs (keyed by repo identity, file SHA-256, and defect
fingerprint) instead of re-solving from scratch.

Safety invariants:
- Secret-redacted before persistence (API keys, bearer tokens, GitHub tokens).
- Never mutates any target repository automatically; lookup returns match tier
  (`exact_verified_match` vs `similar_match_reverify_required`) and requires
  re-verification inside a sandbox when file hashes differ.
- Every record carries an immutable `entry_sha256` for tamper detection.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    _fcntl = None  # type: ignore[assignment]

REPOHISTORY_SCHEMA_VERSION = "1.0"
DEFAULT_HISTORY_PATH = Path(".repoforge") / "repohistory.jsonl"

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:sk|gsk|rk|pk)-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._-]{16,}"),
    re.compile(r"(?i)((?:api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?)[^\s'\",;]{8,}"),
)


@contextmanager
def _history_file_lock(store_path: Path) -> Iterator[None]:
    """Serialize JSONL appends across processes on POSIX hosts."""
    if _fcntl is None:
        yield
        return
    lock_path = store_path.with_name(store_path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as lock_handle:
        _fcntl.flock(lock_handle.fileno(), _fcntl.LOCK_EX)
        try:
            yield
        finally:
            _fcntl.flock(lock_handle.fileno(), _fcntl.LOCK_UN)


def redact_secrets(text: str) -> str:
    """Redact common API keys and bearer tokens before persisting history records."""
    cleaned = text
    for pat in _SECRET_PATTERNS:
        if pat.groups >= 1:
            cleaned = pat.sub(r"\1[REDACTED]", cleaned)
        else:
            cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def normalize_repo_key(raw: str) -> str:
    """Normalize a GitHub URL, owner/repo, or local folder name into a canonical key."""
    cleaned = raw.strip().rstrip("/")
    cleaned = re.sub(r"^https?://github\.com/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\.git$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.casefold()


def compute_bug_fingerprint(patch_path: str, diagnosis: str) -> str:
    norm_diag = re.sub(r"\s+", " ", diagnosis.strip().casefold())
    norm_path = patch_path.strip().replace("\\", "/").lstrip("./").casefold()
    return hashlib.sha256(f"{norm_path}|{norm_diag}".encode("utf-8")).hexdigest()[:16]


class RepoHistoryStore:
    """Append-only JSONL registry of solved repository repairs with SHA-256 integrity."""

    def __init__(self, store_path: str | Path = DEFAULT_HISTORY_PATH) -> None:
        self.store_path = Path(store_path).expanduser().resolve()

    def record_fix(
        self,
        *,
        repo_key: str,
        patch_path: str,
        diagnosis: str,
        unified_diff: str,
        repoband_tier: str,
        model: str,
        verified_in_sandbox: bool,
        before_file_sha256: str = "",
        after_file_sha256: str = "",
        commit_sha: str = "",
        ledger_sha256: str = "",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Persist a secret-redacted solved repair record and return it with entry_sha256."""
        norm_repo = normalize_repo_key(repo_key)
        if not norm_repo:
            raise ValueError("repo_key must be non-empty")
        norm_patch = patch_path.strip().replace("\\", "/").lstrip("./")
        if not norm_patch:
            raise ValueError("patch_path must be non-empty")

        safe_diag = redact_secrets(diagnosis.strip())[:400]
        safe_diff = redact_secrets(unified_diff)[:24_000]
        bug_fp = compute_bug_fingerprint(norm_patch, safe_diag)
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")

        body: dict[str, Any] = {
            "schema_version": REPOHISTORY_SCHEMA_VERSION,
            "timestamp_utc": ts,
            "repo_key": norm_repo,
            "commit_sha": commit_sha.strip(),
            "patch_path": norm_patch,
            "before_file_sha256": before_file_sha256.strip().lower(),
            "after_file_sha256": after_file_sha256.strip().lower(),
            "bug_fingerprint": bug_fp,
            "diagnosis": safe_diag,
            "unified_diff": safe_diff,
            "repoband_tier": repoband_tier.strip() or "unknown",
            "model": model.strip() or "unknown",
            "verified_in_sandbox": bool(verified_in_sandbox),
            "ledger_sha256": ledger_sha256.strip().lower(),
            "tags": sorted({t.strip().casefold() for t in (tags or []) if t.strip()}),
        }
        entry_sha = _canonical_sha256(body)
        record = {
            "fix_id": f"fix-{entry_sha[:12]}",
            **body,
            "entry_sha256": entry_sha,
        }
        line = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        with _history_file_lock(self.store_path):
            with self.store_path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        return record

    def list_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        if not self.store_path.is_file():
            return []
        entries: list[dict[str, Any]] = []
        for line in self.store_path.read_text(encoding="utf-8").splitlines():
            cleaned = line.strip()
            if not cleaned:
                continue
            try:
                obj = json.loads(cleaned)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                entries.append(obj)
        entries.reverse()  # newest first
        return entries[:limit] if limit is not None else entries

    def verify_integrity(self) -> dict[str, Any]:
        """Re-hash each raw JSONL line; flag corrupt lines, hash mismatches, or bad fix_ids."""
        if not self.store_path.is_file():
            return {
                "store_path": str(self.store_path),
                "total_entries": 0,
                "corrupt_lines": [],
                "verified": True,
                "tampered_fix_ids": [],
            }
        total_entries = 0
        tampered: list[str] = []
        corrupt_lines: list[int] = []
        for line_no, raw_line in enumerate(
            self.store_path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            cleaned = raw_line.strip()
            if not cleaned:
                continue
            total_entries += 1
            try:
                item = json.loads(cleaned)
            except json.JSONDecodeError:
                corrupt_lines.append(line_no)
                tampered.append(f"corrupt-line-{line_no}")
                continue
            if not isinstance(item, dict):
                corrupt_lines.append(line_no)
                tampered.append(f"corrupt-line-{line_no}")
                continue
            stored_hash = str(item.get("entry_sha256") or "")
            stored_fix_id = str(item.get("fix_id") or "")
            body = {k: v for k, v in item.items() if k not in {"fix_id", "entry_sha256"}}
            try:
                expected = _canonical_sha256(body)
            except (TypeError, ValueError):
                corrupt_lines.append(line_no)
                tampered.append(stored_fix_id or f"corrupt-line-{line_no}")
                continue
            expected_fix_id = f"fix-{expected[:12]}"
            if not stored_hash or stored_hash != expected or stored_fix_id != expected_fix_id:
                tampered.append(stored_fix_id or f"line-{line_no}")
        return {
            "store_path": str(self.store_path),
            "total_entries": total_entries,
            "corrupt_lines": corrupt_lines,
            "verified": len(tampered) == 0 and len(corrupt_lines) == 0,
            "tampered_fix_ids": tampered,
        }

    def lookup(
        self,
        query: str,
        *,
        file_sha256: str | None = None,
        bug_fingerprint: str | None = None,
        verified_only: bool = False,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Look up solved repository fixes with explicit hash-match safety guidance."""
        norm_query = normalize_repo_key(query)
        target_sha = (file_sha256 or "").strip().lower()
        target_fp = (bug_fingerprint or "").strip().lower()
        tokens = [t for t in re.split(r"[^a-z0-9]+", norm_query) if len(t) >= 2]

        scored: list[tuple[int, dict[str, Any]]] = []
        for item in self.list_entries():
            if verified_only and not item.get("verified_in_sandbox"):
                continue

            repo_key = str(item.get("repo_key") or "")
            item_sha = str(item.get("before_file_sha256") or "").lower()
            item_fp = str(item.get("bug_fingerprint") or "").lower()
            haystack = " ".join(
                [
                    repo_key,
                    str(item.get("patch_path") or ""),
                    str(item.get("diagnosis") or ""),
                    " ".join(item.get("tags") or []),
                ]
            ).casefold()

            score = 0
            match_tier = "similar_match_reverify_required"
            guidance = "Verify diff inside Docker sandbox before applying to a different version."

            if target_sha and item_sha and target_sha == item_sha and repo_key == norm_query:
                score = 100
                if item.get("verified_in_sandbox"):
                    match_tier = "exact_verified_match"
                    guidance = (
                        "Exact repo + pre-fix file SHA-256 match with sandbox verification; "
                        "preview diff and confirm tests pass in your workspace."
                    )
                else:
                    match_tier = "exact_unverified_match"
            elif target_fp and item_fp and target_fp == item_fp:
                score = 85
                match_tier = "fingerprint_match_reverify_required"
            elif norm_query and (norm_query == repo_key or norm_query in repo_key):
                score = 70
            elif tokens and any(tok in haystack for tok in tokens):
                overlap = sum(1 for tok in tokens if tok in haystack)
                score = min(65, 25 + overlap * 15)

            if score > 0:
                if item.get("verified_in_sandbox"):
                    score += 5
                scored.append(
                    (
                        score,
                        {
                            "match_score": score,
                            "match_tier": match_tier,
                            "safety_guidance": guidance,
                            **item,
                        },
                    )
                )

        scored.sort(
            key=lambda pair: (-pair[0], str(pair[1].get("timestamp_utc") or "")), reverse=False
        )
        matches = [m for _, m in scored[:limit]]
        return {
            "query": query,
            "file_sha256": target_sha or None,
            "matches_found": len(matches),
            "matches": matches,
        }

    def import_benchmark_report(self, report: dict[str, Any]) -> list[dict[str, Any]]:
        """Import passing Fail->Pass repairs from a RepoForge RF-09 repair-bench JSON report."""
        imported: list[dict[str, Any]] = []
        model = str(report.get("model") or "unknown")
        ledger_sha = str(report.get("ledger_sha256") or "")
        for case in report.get("cases") or []:
            if not case.get("fail_to_pass"):
                continue
            rec = self.record_fix(
                repo_key=str(case.get("case_id") or "unknown"),
                patch_path=str(case.get("patch_path") or "unknown"),
                diagnosis=str(case.get("diagnosis") or case.get("title") or ""),
                unified_diff=(
                    f"# Verified repair in {case.get('case_id')} ({case.get('patch_path')})"
                ),
                repoband_tier=str(case.get("intended_tier") or "nail"),
                model=model,
                verified_in_sandbox=bool(case.get("execution_is_sandboxed")),
                ledger_sha256=ledger_sha,
                tags=[str(case.get("repo_class") or ""), "rf09"],
            )
            imported.append(rec)
        return imported

    def export_bundle(
        self, output_path: str | Path, *, verified_only: bool = True
    ) -> dict[str, Any]:
        """Export tamper-verified RepoHistory entries to a shareable JSONL file."""
        dest = Path(output_path).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        exported: list[dict[str, Any]] = []
        skipped_tampered = 0
        for item in reversed(self.list_entries()):
            if verified_only and not item.get("verified_in_sandbox"):
                continue
            stored_hash = str(item.get("entry_sha256") or "")
            stored_fix_id = str(item.get("fix_id") or "")
            body = {k: v for k, v in item.items() if k not in {"fix_id", "entry_sha256"}}
            expected = _canonical_sha256(body)
            if (
                not stored_hash
                or stored_hash != expected
                or stored_fix_id != f"fix-{expected[:12]}"
            ):
                skipped_tampered += 1
                continue
            exported.append(item)
        with dest.open("w", encoding="utf-8") as handle:
            for item in exported:
                handle.write(
                    json.dumps(item, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
                )
        return {
            "output_path": str(dest),
            "exported_entries": len(exported),
            "skipped_tampered": skipped_tampered,
            "verified_only": verified_only,
        }

    def merge_from(self, source_path: str | Path) -> dict[str, Any]:
        """Merge a shared RepoHistory JSONL file, rejecting tampered entries and deduplicating."""
        src = Path(source_path).expanduser().resolve()
        if not src.is_file():
            raise ValueError(f"RepoHistory merge source not found: {src}")

        with _history_file_lock(self.store_path):
            existing_hashes = {
                str(e.get("entry_sha256") or "")
                for e in self.list_entries()
                if e.get("entry_sha256")
            }
            added = 0
            duplicates = 0
            rejected_tampered = 0
            to_append: list[dict[str, Any]] = []

            for line in src.read_text(encoding="utf-8").splitlines():
                cleaned = line.strip()
                if not cleaned:
                    continue
                try:
                    item = json.loads(cleaned)
                except json.JSONDecodeError:
                    rejected_tampered += 1
                    continue
                if not isinstance(item, dict):
                    rejected_tampered += 1
                    continue
                stored_hash = str(item.get("entry_sha256") or "")
                stored_fix_id = str(item.get("fix_id") or "")
                body = {k: v for k, v in item.items() if k not in {"fix_id", "entry_sha256"}}
                try:
                    expected = _canonical_sha256(body)
                except (TypeError, ValueError):
                    rejected_tampered += 1
                    continue
                if (
                    not stored_hash
                    or stored_hash != expected
                    or stored_fix_id != f"fix-{expected[:12]}"
                ):
                    rejected_tampered += 1
                    continue
                if stored_hash in existing_hashes:
                    duplicates += 1
                    continue
                existing_hashes.add(stored_hash)
                to_append.append(item)
                added += 1

            if to_append:
                self.store_path.parent.mkdir(parents=True, exist_ok=True)
                with self.store_path.open("a", encoding="utf-8") as handle:
                    for item in to_append:
                        handle.write(
                            json.dumps(item, sort_keys=True, ensure_ascii=False, allow_nan=False)
                            + "\n"
                        )

        return {
            "store_path": str(self.store_path),
            "source_path": str(src),
            "added": added,
            "duplicates_skipped": duplicates,
            "rejected_tampered": rejected_tampered,
        }

    def stats(self) -> dict[str, Any]:
        entries = self.list_entries()
        unique_repos = sorted({str(e.get("repo_key") or "") for e in entries if e.get("repo_key")})
        verified = sum(1 for e in entries if e.get("verified_in_sandbox"))
        models: dict[str, int] = {}
        for e in entries:
            m = str(e.get("model") or "unknown")
            models[m] = models.get(m, 0) + 1
        return {
            "store_path": str(self.store_path),
            "total_fixes": len(entries),
            "unique_repos": len(unique_repos),
            "sandbox_verified_fixes": verified,
            "models_used": models,
        }


def render_history_markdown(entries: list[dict[str, Any]], *, title: str = "RepoHistory") -> str:
    lines = [f"# {title}", ""]
    if not entries:
        lines.append("_No solved repository records found._")
        return "\n".join(lines)
    lines.append("| Fix ID | Repo | File | Tier | Sandbox Verified | Model | Diagnosis |")
    lines.append("|---|---|---|---|---|---|---|")
    for e in entries:
        ver = "YES" if e.get("verified_in_sandbox") else "no"
        diag = str(e.get("diagnosis") or "").replace("|", "/")[:60]
        lines.append(
            f"| `{e.get('fix_id')}` | `{e.get('repo_key')}` | `{e.get('patch_path')}` | "
            f"`{e.get('repoband_tier')}` | {ver} | `{e.get('model')}` | {diag} |"
        )
    lines.append("")
    return "\n".join(lines)
