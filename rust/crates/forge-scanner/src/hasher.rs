//! Deterministic SHA-256 hashing utilities for files, bytes, and repository trees.

use sha2::{Digest, Sha256};
use std::fs::{self, File};
use std::io::{BufReader, Read};
use std::path::Path;
use walkdir::WalkDir;

use crate::{ignored_file, ScanError, IGNORED_DIRS};

/// Compute lowercase hexadecimal SHA-256 digest of raw bytes.
#[must_use]
pub fn sha256_bytes(data: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(data);
    let digest = hasher.finalize();
    bytes_to_hex(&digest)
}

/// Compute lowercase hexadecimal SHA-256 digest of a UTF-8 string.
#[must_use]
pub fn sha256_str(data: &str) -> String {
    sha256_bytes(data.as_bytes())
}

/// Compute SHA-256 of a single file incrementally using bounded 8 KiB buffers.
///
/// # Errors
/// Returns `ScanError::Read` if the file cannot be opened or read.
pub fn sha256_file(path: impl AsRef<Path>) -> Result<String, ScanError> {
    let file = File::open(path.as_ref()).map_err(|e| ScanError::Read(e.to_string()))?;
    let mut reader = BufReader::new(file);
    let mut hasher = Sha256::new();
    let mut buf = [0_u8; 8 * 1024];
    loop {
        let n = reader
            .read(&mut buf)
            .map_err(|e| ScanError::Read(e.to_string()))?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(bytes_to_hex(&hasher.finalize()))
}

/// Compute a deterministic SHA-256 digest over all non-ignored files in a repository tree.
///
/// Streams every file incrementally (including files larger than `max_file_bytes`)
/// so tree hashes are never silently partial. Returns `(tree_sha256, hashed_file_count)`.
///
/// # Errors
/// Returns `ScanError` if `root` is not a directory or traversal/read fails.
pub fn sha256_tree(root: impl AsRef<Path>, _max_file_bytes: u64) -> Result<(String, u64), ScanError> {
    let root = root
        .as_ref()
        .canonicalize()
        .map_err(|e| ScanError::Metadata(e.to_string()))?;
    if !root.is_dir() {
        return Err(ScanError::NotDirectory(root));
    }

    let mut entries: Vec<(String, String)> = Vec::new();
    for entry in WalkDir::new(&root)
        .follow_links(false)
        .into_iter()
        .filter_entry(|entry| {
            if entry.depth() == 0 {
                return true;
            }
            let name = entry.file_name().to_string_lossy();
            !(entry.file_type().is_dir() && IGNORED_DIRS.contains(&name.as_ref()))
        })
    {
        let entry = entry.map_err(|e| ScanError::Walk(e.to_string()))?;
        if !entry.file_type().is_file() || ignored_file(entry.path()) {
            continue;
        }
        let _ = fs::metadata(entry.path()).map_err(|e| ScanError::Metadata(e.to_string()))?;
        let rel = entry
            .path()
            .strip_prefix(&root)
            .unwrap_or(entry.path())
            .to_string_lossy()
            .replace('\\', "/");
        let file_hash = sha256_file(entry.path())?;
        entries.push((rel, file_hash));
    }

    entries.sort_by(|a, b| a.0.cmp(&b.0));

    let mut tree_hasher = Sha256::new();
    for (rel, digest) in &entries {
        tree_hasher.update(rel.as_bytes());
        tree_hasher.update(b"\0");
        tree_hasher.update(digest.as_bytes());
        tree_hasher.update(b"\n");
    }
    let count = u64::try_from(entries.len()).unwrap_or(u64::MAX);
    Ok((bytes_to_hex(&tree_hasher.finalize()), count))
}

fn bytes_to_hex(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0f) as usize] as char);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn sha256_matches_known_nist_vector() {
        assert_eq!(
            sha256_str("abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }

    #[test]
    fn sha256_tree_is_deterministic_and_sensitive_to_changes() {
        let dir = tempdir().expect("tempdir");
        fs::write(dir.path().join("a.py"), "x = 1\n").expect("write a");
        fs::write(dir.path().join("b.py"), "y = 2\n").expect("write b");

        let (h1, c1) = sha256_tree(dir.path(), 5 * 1024 * 1024).expect("hash 1");
        let (h2, c2) = sha256_tree(dir.path(), 5 * 1024 * 1024).expect("hash 2");
        assert_eq!(h1, h2);
        assert_eq!(c1, 2);
        assert_eq!(c2, 2);

        fs::write(dir.path().join("b.py"), "y = 3\n").expect("mutate b");
        let (h3, _) = sha256_tree(dir.path(), 5 * 1024 * 1024).expect("hash 3");
        assert_ne!(h1, h3);
    }
}
