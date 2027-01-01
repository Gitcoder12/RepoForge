//! Fast, read-only repository inventory scanning for `RepoForge`.
//!
//! The scanner never executes project code and never mutates the target repository.

pub mod bootstrap;
pub mod hasher;
pub mod policy;

use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

pub(crate) const IGNORED_DIRS: &[&str] = &[
    ".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv", "env",
    "target", "dist", "build", ".idea", ".vscode", ".pytest_cache", ".mypy_cache",
    ".tox", "coverage",
];

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LanguageStats {
    pub files: u64,
    pub bytes: u64,
    pub lines: u64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScanConfig {
    pub max_file_bytes: u64,
    pub follow_links: bool,
}

impl Default for ScanConfig {
    fn default() -> Self {
        Self {
            max_file_bytes: 5 * 1024 * 1024,
            follow_links: false,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScanReport {
    pub root: PathBuf,
    pub total_files: u64,
    pub total_bytes: u64,
    pub total_lines: u64,
    pub skipped_large_files: u64,
    pub languages: BTreeMap<String, LanguageStats>,
    pub build_manifests: Vec<PathBuf>,
}

#[derive(Debug)]
pub enum ScanError {
    NotDirectory(PathBuf),
    Walk(String),
    Metadata(String),
    Read(String),
}

impl std::fmt::Display for ScanError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::NotDirectory(path) => write!(f, "repository path is not a directory: {}", path.display()),
            Self::Walk(message) => write!(f, "repository traversal failed: {message}"),
            Self::Metadata(message) => write!(f, "file metadata failed: {message}"),
            Self::Read(message) => write!(f, "file read failed: {message}"),
        }
    }
}

impl std::error::Error for ScanError {}

fn language_for(path: &Path) -> Option<&'static str> {
    match path.extension()?.to_str()?.to_ascii_lowercase().as_str() {
        "py" | "pyi" => Some("Python"),
        "rs" => Some("Rust"),
        "js" | "mjs" | "cjs" => Some("JavaScript"),
        "ts" | "tsx" => Some("TypeScript"),
        "jsx" => Some("React"),
        "go" => Some("Go"),
        "java" => Some("Java"),
        "c" => Some("C"),
        "cc" | "cpp" | "cxx" | "hpp" => Some("C++"),
        "cs" => Some("C#"),
        "rb" => Some("Ruby"),
        "php" => Some("PHP"),
        "sh" | "bash" => Some("Shell"),
        "html" => Some("HTML"),
        "css" => Some("CSS"),
        "md" => Some("Markdown"),
        "json" => Some("JSON"),
        "toml" => Some("TOML"),
        "yaml" | "yml" => Some("YAML"),
        _ => None,
    }
}

pub(crate) fn ignored_file(path: &Path) -> bool {
    let Some(ext) = path.extension().and_then(|v| v.to_str()) else {
        return false;
    };
    matches!(
        ext.to_ascii_lowercase().as_str(),
        "pyc"
            | "pyo"
            | "so"
            | "dll"
            | "dylib"
            | "exe"
            | "png"
            | "jpg"
            | "jpeg"
            | "gif"
            | "ico"
            | "mp4"
            | "mp3"
            | "wav"
            | "pdf"
            | "zip"
            | "tgz"
    )
}

/// Scan a repository read-only and return file, byte, line, language, and manifest statistics.
///
/// # Errors
/// Returns `ScanError` if `root` is not a directory or file traversal/read fails.
pub fn scan_repository(root: impl AsRef<Path>, config: &ScanConfig) -> Result<ScanReport, ScanError> {
    let root = root.as_ref().canonicalize().map_err(|e| ScanError::Metadata(e.to_string()))?;
    if !root.is_dir() {
        return Err(ScanError::NotDirectory(root));
    }

    let mut report = ScanReport {
        root: root.clone(),
        total_files: 0,
        total_bytes: 0,
        total_lines: 0,
        skipped_large_files: 0,
        languages: BTreeMap::new(),
        build_manifests: Vec::new(),
    };

    for entry in WalkDir::new(&root).follow_links(config.follow_links).into_iter().filter_entry(|entry| {
        if entry.depth() == 0 {
            return true;
        }
        let name = entry.file_name().to_string_lossy();
        !(entry.file_type().is_dir() && IGNORED_DIRS.contains(&name.as_ref()))
    }) {
        let entry = entry.map_err(|e| ScanError::Walk(e.to_string()))?;
        if !entry.file_type().is_file() || ignored_file(entry.path()) {
            continue;
        }
        let relative = entry.path().strip_prefix(&root).unwrap_or(entry.path()).to_path_buf();
        let metadata = fs::metadata(entry.path()).map_err(|e| ScanError::Metadata(e.to_string()))?;
        let bytes = metadata.len();
        report.total_files += 1;
        report.total_bytes += bytes;

        let file_name = entry.file_name().to_string_lossy();
        if matches!(file_name.as_ref(), "Cargo.toml" | "pyproject.toml" | "package.json" |
                    "go.mod" | "pom.xml" | "build.gradle" | "CMakeLists.txt" | "Makefile") {
            report.build_manifests.push(relative.clone());
        }

        if let Some(language) = language_for(entry.path()) {
            let stats = report.languages.entry(language.to_string()).or_insert(LanguageStats {
                files: 0, bytes: 0, lines: 0,
            });
            stats.files += 1;
            stats.bytes += bytes;
            if bytes <= config.max_file_bytes {
                let content = fs::read(entry.path()).map_err(|e| ScanError::Read(e.to_string()))?;
                if let Ok(text) = std::str::from_utf8(&content) {
                    let lines = if text.is_empty() { 0 } else { text.lines().count() as u64 };
                    stats.lines += lines;
                    report.total_lines += lines;
                }
            }
        }
        if bytes > config.max_file_bytes {
            report.skipped_large_files += 1;
        }
    }
    report.build_manifests.sort();
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use tempfile::tempdir;

    #[test]
    fn inventories_files_and_languages_without_mutating_repo() {
        let temp = tempdir().expect("tempdir");
        fs::create_dir(temp.path().join("src")).expect("src dir");
        fs::create_dir(temp.path().join("target")).expect("ignored dir");
        fs::write(temp.path().join("src/main.rs"), "fn main() {}\n").expect("rust file");
        fs::write(temp.path().join("pyproject.toml"), "[project]\nname='sample'\n").expect("manifest");
        fs::write(temp.path().join("target/ignored.rs"), "ignored").expect("ignored file");

        let report = scan_repository(temp.path(), &ScanConfig::default()).expect("scan");
        assert_eq!(report.total_files, 2);
        assert_eq!(report.languages["Rust"].files, 1);
        assert_eq!(report.languages["Rust"].lines, 1);
        assert_eq!(report.build_manifests.len(), 1);
        assert!(temp.path().join("src/main.rs").exists());
    }

    #[test]
    fn respects_file_size_limit_for_line_counting() {
        let temp = tempdir().expect("tempdir");
        fs::write(temp.path().join("large.py"), "line1\nline2\n").expect("file");
        let config = ScanConfig { max_file_bytes: 1, follow_links: false };
        let report = scan_repository(temp.path(), &config).expect("scan");
        assert_eq!(report.total_files, 1);
        assert_eq!(report.skipped_large_files, 1);
        assert_eq!(report.total_lines, 0);
    }

    #[test]
    fn rejects_missing_root() {
        let result = scan_repository("path-that-does-not-exist-for-repoforge-test", &ScanConfig::default());
        assert!(result.is_err());
    }
}
