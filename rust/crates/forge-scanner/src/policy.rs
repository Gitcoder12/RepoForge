//! Shared 5-checkpoint fail-closed Policy-as-Code guard and SHA-256 audit chain.

use serde::{Deserialize, Serialize};

use crate::hasher::sha256_str;

pub const GENESIS_HASH: &str = "0000000000000000000000000000000000000000000000000000000000000000";

const PROTECTED_PREFIXES: &[&str] = &[
    ".git/",
    ".github/workflows/",
    ".githooks/",
    ".ssh/",
    "secrets/",
];

const PROTECTED_EXACT: &[&str] = &[
    ".git",
    ".env",
    ".env.local",
    ".env.production",
    ".env.secret",
    "id_rsa",
    "id_ed25519",
];

const PROTECTED_SUFFIXES: &[&str] = &[".pem", ".key", ".p12", ".pfx", ".jks"];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PolicyCheckpoint {
    Intent,
    Plan,
    ToolCall,
    Approval,
    Output,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "UPPERCASE")]
pub enum PolicyDecision {
    Allow,
    Block,
    Review,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PolicyEvaluation {
    pub checkpoint: PolicyCheckpoint,
    pub decision: PolicyDecision,
    pub rule_id: String,
    pub reason: String,
    pub normalized_path: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PolicyAuditRecord {
    pub sequence: u64,
    pub checkpoint: PolicyCheckpoint,
    pub decision: PolicyDecision,
    pub rule_id: String,
    pub reason: String,
    pub target: String,
    pub prev_hash: String,
    pub event_hash: String,
}

/// Normalize a repository-relative path and fail closed on traversal, absolute paths, or NUL bytes.
///
/// # Errors
/// Returns an error string when the path is empty, absolute, contains NUL bytes, or traverses upward.
pub fn normalize_safe_path(raw: &str) -> Result<String, String> {
    if raw.is_empty() || raw.trim().is_empty() {
        return Err("empty path is denied".to_string());
    }
    if raw.contains('\0') {
        return Err("NUL byte in path is denied".to_string());
    }
    let replaced = raw.replace('\\', "/");
    if replaced.starts_with('/') || replaced.starts_with("~/") {
        return Err("absolute or home-relative path is denied".to_string());
    }
    // Reject Windows drive letters like C:/foo
    let bytes = replaced.as_bytes();
    if bytes.len() >= 2 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':' {
        return Err("drive-qualified path is denied".to_string());
    }

    let mut parts: Vec<&str> = Vec::new();
    for segment in replaced.split('/') {
        match segment {
            "" | "." => {}
            ".." => {
                return Err("parent directory traversal '..' is denied".to_string());
            }
            other => parts.push(other),
        }
    }
    if parts.is_empty() {
        return Err("path resolves to repository root; explicit file path required".to_string());
    }
    Ok(parts.join("/"))
}

/// Evaluate whether a repository path write is allowed under fail-closed `RepoForge` policy.
#[must_use]
pub fn evaluate_path_policy(
    raw_path: &str,
    checkpoint: PolicyCheckpoint,
    allowed_prefixes: Option<&[&str]>,
) -> PolicyEvaluation {
    let normalized = match normalize_safe_path(raw_path) {
        Ok(p) => p,
        Err(reason) => {
            return PolicyEvaluation {
                checkpoint,
                decision: PolicyDecision::Block,
                rule_id: "POL-PATH-001".to_string(),
                reason,
                normalized_path: None,
            };
        }
    };

    let lower = normalized.to_ascii_lowercase();
    let file_name = lower.rsplit('/').next().unwrap_or(&lower);

    if PROTECTED_EXACT.contains(&lower.as_str())
        || PROTECTED_EXACT.contains(&file_name)
        || PROTECTED_PREFIXES.iter().any(|p| lower.starts_with(p))
        || PROTECTED_SUFFIXES.iter().any(|s| lower.ends_with(s))
        || file_name.starts_with(".env.")
    {
        return PolicyEvaluation {
            checkpoint,
            decision: PolicyDecision::Block,
            rule_id: "POL-PATH-002".to_string(),
            reason: format!("protected path '{normalized}' cannot be modified"),
            normalized_path: Some(normalized),
        };
    }

    if let Some(prefixes) = allowed_prefixes {
        if prefixes.is_empty() {
            return PolicyEvaluation {
                checkpoint,
                decision: PolicyDecision::Block,
                rule_id: "POL-SCOPE-001".to_string(),
                reason: "empty allowed_prefixes fails closed".to_string(),
                normalized_path: Some(normalized),
            };
        }
        let in_scope = prefixes.iter().any(|prefix| {
            let clean = prefix.trim_matches('/');
            !clean.is_empty()
                && (normalized == clean || normalized.starts_with(&format!("{clean}/")))
        });
        if !in_scope {
            return PolicyEvaluation {
                checkpoint,
                decision: PolicyDecision::Block,
                rule_id: "POL-SCOPE-002".to_string(),
                reason: format!("path '{normalized}' is outside declared allowed scope"),
                normalized_path: Some(normalized),
            };
        }
    }

    PolicyEvaluation {
        checkpoint,
        decision: PolicyDecision::Allow,
        rule_id: "POL-ALLOW-001".to_string(),
        reason: "path passed fail-closed policy checks".to_string(),
        normalized_path: Some(normalized),
    }
}

/// Compute the deterministic canonical hash for an audit record (excluding `event_hash`).
#[must_use]
pub fn compute_audit_hash(
    sequence: u64,
    checkpoint: PolicyCheckpoint,
    decision: PolicyDecision,
    rule_id: &str,
    reason: &str,
    target: &str,
    prev_hash: &str,
) -> String {
    let payload = serde_json::json!({
        "checkpoint": checkpoint,
        "decision": decision,
        "prev_hash": prev_hash,
        "reason": reason,
        "rule_id": rule_id,
        "sequence": sequence,
        "target": target,
    });
    sha256_str(&payload.to_string())
}

/// Append a new hash-chained audit record.
#[must_use]
pub fn append_audit_record(
    chain: &mut Vec<PolicyAuditRecord>,
    eval: &PolicyEvaluation,
    target: &str,
) -> PolicyAuditRecord {
    let sequence = u64::try_from(chain.len()).unwrap_or(u64::MAX) + 1;
    let prev_hash = chain
        .last()
        .map_or_else(|| GENESIS_HASH.to_string(), |r| r.event_hash.clone());
    let event_hash = compute_audit_hash(
        sequence,
        eval.checkpoint,
        eval.decision,
        &eval.rule_id,
        &eval.reason,
        target,
        &prev_hash,
    );
    let rec = PolicyAuditRecord {
        sequence,
        checkpoint: eval.checkpoint,
        decision: eval.decision,
        rule_id: eval.rule_id.clone(),
        reason: eval.reason.clone(),
        target: target.to_string(),
        prev_hash,
        event_hash,
    };
    chain.push(rec.clone());
    rec
}

/// Verify full sequence continuity and SHA-256 hash integrity of a policy audit chain.
#[must_use]
pub fn verify_audit_chain(chain: &[PolicyAuditRecord]) -> bool {
    let mut expected_prev = GENESIS_HASH.to_string();
    for (idx, rec) in chain.iter().enumerate() {
        let expected_seq = u64::try_from(idx).unwrap_or(u64::MAX) + 1;
        if rec.sequence != expected_seq || rec.prev_hash != expected_prev {
            return false;
        }
        let recomputed = compute_audit_hash(
            rec.sequence,
            rec.checkpoint,
            rec.decision,
            &rec.rule_id,
            &rec.reason,
            &rec.target,
            &rec.prev_hash,
        );
        if rec.event_hash != recomputed {
            return false;
        }
        expected_prev.clone_from(&rec.event_hash);
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn blocks_traversal_nul_windows_and_protected_paths() {
        for bad in [
            "",
            "   ",
            "src/foo\0bar.py",
            "../secret.py",
            "src/../../.git/config",
            r"src\..\.env",
            "/etc/passwd",
            "C:\\Windows\\system32\\cmd.exe",
            ".git/HEAD",
            ".github/workflows/ci.yml",
            ".env",
            "config/.env.production",
            "keys/prod.pem",
        ] {
            let res = evaluate_path_policy(bad, PolicyCheckpoint::ToolCall, None);
            assert_eq!(res.decision, PolicyDecision::Block, "should block {bad}");
        }
    }

    #[test]
    fn enforces_allowed_prefixes_fail_closed() {
        let allowed = evaluate_path_policy(
            "packages/core/calc.py",
            PolicyCheckpoint::ToolCall,
            Some(&["packages/core"]),
        );
        assert_eq!(allowed.decision, PolicyDecision::Allow);

        let sibling = evaluate_path_policy(
            "packages/billing/invoice.py",
            PolicyCheckpoint::ToolCall,
            Some(&["packages/core"]),
        );
        assert_eq!(sibling.decision, PolicyDecision::Block);
        assert_eq!(sibling.rule_id, "POL-SCOPE-002");

        let empty_scope = evaluate_path_policy("src/app.py", PolicyCheckpoint::ToolCall, Some(&[]));
        assert_eq!(empty_scope.decision, PolicyDecision::Block);
        assert_eq!(empty_scope.rule_id, "POL-SCOPE-001");
    }

    #[test]
    fn audit_chain_detects_tampering() {
        let mut chain = Vec::new();
        let e1 = evaluate_path_policy("src/app.py", PolicyCheckpoint::Plan, None);
        let e2 = evaluate_path_policy(".env", PolicyCheckpoint::ToolCall, None);
        let _ = append_audit_record(&mut chain, &e1, "src/app.py");
        let _ = append_audit_record(&mut chain, &e2, ".env");
        assert!(verify_audit_chain(&chain));

        chain[0].reason = "tampered".to_string();
        assert!(!verify_audit_chain(&chain));
    }
}
