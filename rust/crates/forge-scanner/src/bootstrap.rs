//! Read-only `.bootstrap` contract generator (RF-05.x / V-07).
//!
//! Inspects repository manifests, workspace layout, and test presence without
//! executing any project code, emitting a deterministic, reviewable contract.

use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;
use std::fs;
use std::path::Path;

use crate::hasher::sha256_str;
use crate::{scan_repository, ScanConfig, ScanError};

pub const BOOTSTRAP_SCHEMA_VERSION: &str = "1.0";

const CODE_LANGUAGES: &[&str] = &[
    "Python",
    "Rust",
    "JavaScript",
    "TypeScript",
    "React",
    "Go",
    "Java",
    "C",
    "C++",
    "C#",
    "Ruby",
    "PHP",
    "Shell",
];

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RepoClass {
    PythonOnly,
    MultiLanguage,
    NoTestSuite,
    Monorepo,
    Unsupported,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BootstrapStatus {
    Ready,
    Ambiguous,
    Unsupported,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BootstrapContract {
    pub schema_version: String,
    pub status: BootstrapStatus,
    pub repo_class: RepoClass,
    pub primary_language: Option<String>,
    pub languages: Vec<String>,
    pub package_managers: Vec<String>,
    pub build_commands: Vec<String>,
    pub test_commands: Vec<String>,
    pub has_test_suite: bool,
    pub workspace_members: Vec<String>,
    pub manifests: Vec<String>,
    pub reasons: Vec<String>,
    pub contract_sha256: String,
}

fn detect_workspace_members(root: &Path, manifests: &[String]) -> Vec<String> {
    let mut members = BTreeSet::new();

    // 1. Subdirectories under standard monorepo roots containing manifests or source dirs
    for mono_dir in ["packages", "services", "apps", "crates", "libs", "modules"] {
        let candidate = root.join(mono_dir);
        if candidate.is_dir() {
            if let Ok(entries) = fs::read_dir(&candidate) {
                for entry in entries.flatten() {
                    if entry.path().is_dir() {
                        let name = entry.file_name().to_string_lossy().to_string();
                        if !name.starts_with('.') {
                            members.insert(format!("{mono_dir}/{name}"));
                        }
                    }
                }
            }
        }
    }

    // 2. Nested build manifests at depth >= 1
    for manifest in manifests {
        if let Some((parent, _)) = manifest.rsplit_once('/') {
            if !parent.is_empty() && !parent.starts_with("tests") {
                members.insert(parent.to_string());
            }
        }
    }

    // 3. Cargo [workspace] explicit signal
    let cargo_toml = root.join("Cargo.toml");
    if let Ok(text) = fs::read_to_string(&cargo_toml) {
        if text.contains("[workspace]") && members.is_empty() {
            members.insert("workspace-root".to_string());
        }
    }

    // 4. package.json "workspaces" explicit signal
    let pkg_json = root.join("package.json");
    if let Ok(text) = fs::read_to_string(&pkg_json) {
        if text.contains("\"workspaces\"") && members.is_empty() {
            members.insert("npm-workspaces".to_string());
        }
    }

    members.into_iter().collect()
}

fn has_test_files(root: &Path) -> bool {
    for dir_name in ["tests", "test", "__tests__", "spec"] {
        if root.join(dir_name).is_dir() {
            return true;
        }
    }
    if let Ok(entries) = fs::read_dir(root) {
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().to_ascii_lowercase();
            if name.starts_with("test_")
                || name.ends_with("_test.py")
                || name.ends_with(".test.js")
                || name.ends_with(".test.ts")
                || name.ends_with("_test.go")
            {
                return true;
            }
        }
    }
    // Check one level inside monorepo subpackages
    for mono_dir in ["packages", "services", "apps", "crates"] {
        let base = root.join(mono_dir);
        if let Ok(entries) = fs::read_dir(&base) {
            for entry in entries.flatten() {
                if entry.path().is_dir()
                    && (entry.path().join("tests").is_dir()
                        || entry.path().join("test").is_dir()
                        || entry.path().join("__tests__").is_dir())
                {
                    return true;
                }
            }
        }
    }
    false
}

/// Inspect a repository read-only and emit a deterministic `.bootstrap` contract.
///
/// # Errors
/// Returns `ScanError` if `root` does not exist or cannot be read.
#[allow(clippy::too_many_lines)]
pub fn generate_bootstrap_contract(root: impl AsRef<Path>) -> Result<BootstrapContract, ScanError> {
    let root_path = root
        .as_ref()
        .canonicalize()
        .map_err(|e| ScanError::Metadata(e.to_string()))?;
    let report = scan_repository(&root_path, &ScanConfig::default())?;

    let mut code_langs: Vec<(String, u64)> = report
        .languages
        .iter()
        .filter(|(lang, _)| CODE_LANGUAGES.contains(&lang.as_str()))
        .map(|(lang, stats)| (lang.clone(), stats.files))
        .collect();
    code_langs.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let languages: Vec<String> = code_langs.iter().map(|(l, _)| l.clone()).collect();
    let primary_language = languages.first().cloned();

    let manifests: Vec<String> = report
        .build_manifests
        .iter()
        .map(|p| p.to_string_lossy().replace('\\', "/"))
        .collect();

    let mut package_managers = BTreeSet::new();
    let mut build_commands = Vec::new();
    let mut test_commands = Vec::new();
    let mut reasons = Vec::new();

    // Detect Python tooling
    let has_pyproject = root_path.join("pyproject.toml").is_file();
    let has_requirements = root_path.join("requirements.txt").is_file();
    let has_setup_py = root_path.join("setup.py").is_file();
    let has_uv_lock = root_path.join("uv.lock").is_file();
    let has_poetry_lock = root_path.join("poetry.lock").is_file();

    if has_uv_lock {
        package_managers.insert("uv".to_string());
        build_commands.push("uv sync".to_string());
    } else if has_poetry_lock {
        package_managers.insert("poetry".to_string());
        build_commands.push("poetry install".to_string());
    } else if has_pyproject || has_setup_py {
        package_managers.insert("pip".to_string());
        build_commands.push("python3 -m pip install -e .".to_string());
    } else if has_requirements {
        package_managers.insert("pip".to_string());
        build_commands.push("python3 -m pip install -r requirements.txt".to_string());
    }

    // Detect Node/JS/TS tooling
    let pkg_json_path = root_path.join("package.json");
    let has_package_json = pkg_json_path.is_file();
    if has_package_json {
        let has_pkg_test_script = fs::read_to_string(&pkg_json_path)
            .ok()
            .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
            .and_then(|v| {
                v.get("scripts")
                    .and_then(|sc| sc.get("test"))
                    .and_then(serde_json::Value::as_str)
                    .map(|t| !t.trim().is_empty())
            })
            .unwrap_or(false);

        if root_path.join("pnpm-lock.yaml").is_file() {
            package_managers.insert("pnpm".to_string());
            build_commands.push("pnpm install --frozen-lockfile".to_string());
            if has_pkg_test_script {
                test_commands.push("pnpm test".to_string());
            }
        } else if root_path.join("yarn.lock").is_file() {
            package_managers.insert("yarn".to_string());
            build_commands.push("yarn install --frozen-lockfile".to_string());
            if has_pkg_test_script {
                test_commands.push("yarn test".to_string());
            }
        } else {
            package_managers.insert("npm".to_string());
            build_commands.push("npm install".to_string());
            if has_pkg_test_script {
                test_commands.push("npm test".to_string());
            }
        }
    }

    // Detect Rust tooling
    if root_path.join("Cargo.toml").is_file() {
        package_managers.insert("cargo".to_string());
        build_commands.push("cargo build --workspace".to_string());
        test_commands.push("cargo test --workspace".to_string());
    }

    // Detect Go tooling
    if root_path.join("go.mod").is_file() {
        package_managers.insert("go".to_string());
        build_commands.push("go build ./...".to_string());
        test_commands.push("go test ./...".to_string());
    }

    let has_tests = has_test_files(&root_path);
    if languages.iter().any(|l| l == "Python") && has_tests {
        test_commands.push("pytest -q".to_string());
    }
    if languages.iter().any(|l| l == "JavaScript" || l == "TypeScript")
        && !has_package_json
        && has_tests
    {
        test_commands.push("node --test".to_string());
    }

    let workspace_members = detect_workspace_members(&root_path, &manifests);
    let is_monorepo = workspace_members.len() >= 2;

    // Classify into V-01 repo classes
    let (repo_class, status) = if languages.is_empty() {
        reasons.push("no supported source code languages detected".to_string());
        (RepoClass::Unsupported, BootstrapStatus::Unsupported)
    } else if is_monorepo {
        (RepoClass::Monorepo, BootstrapStatus::Ready)
    } else if !has_tests && test_commands.is_empty() {
        reasons.push(
            "no existing test suite detected; requires pre-registered acceptance oracle".to_string(),
        );
        (RepoClass::NoTestSuite, BootstrapStatus::Ready)
    } else if languages.len() > 1 {
        (RepoClass::MultiLanguage, BootstrapStatus::Ready)
    } else if languages.len() == 1 && languages[0] == "Python" {
        (RepoClass::PythonOnly, BootstrapStatus::Ready)
    } else if package_managers.is_empty() && test_commands.is_empty() {
        reasons.push("single non-Python language with no recognized build/test manifest".to_string());
        (RepoClass::Unsupported, BootstrapStatus::Ambiguous)
    } else {
        (RepoClass::MultiLanguage, BootstrapStatus::Ready)
    };

    // Detect ambiguous conflicting Python lockfiles
    if has_uv_lock && has_poetry_lock {
        reasons.push("conflicting Python lockfiles detected (uv.lock and poetry.lock)".to_string());
    }
    let final_status = if has_uv_lock && has_poetry_lock {
        BootstrapStatus::Ambiguous
    } else {
        status
    };

    let mut contract = BootstrapContract {
        schema_version: BOOTSTRAP_SCHEMA_VERSION.to_string(),
        status: final_status,
        repo_class,
        primary_language,
        languages,
        package_managers: package_managers.into_iter().collect(),
        build_commands,
        test_commands,
        has_test_suite: has_tests,
        workspace_members,
        manifests,
        reasons,
        contract_sha256: String::new(),
    };

    let canonical = serde_json::to_string(&contract)
        .map_err(|e| ScanError::Metadata(format!("serialize bootstrap contract: {e}")))?;
    contract.contract_sha256 = sha256_str(&canonical);
    Ok(contract)
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn classifies_python_only_repo() {
        let dir = tempdir().expect("tempdir");
        fs::create_dir_all(dir.path().join("tests")).expect("tests");
        fs::write(dir.path().join("pyproject.toml"), "[project]\nname='demo'\n").expect("toml");
        fs::write(dir.path().join("app.py"), "def add(a, b): return a + b\n").expect("py");
        fs::write(dir.path().join("tests/test_app.py"), "def test_ok(): assert True\n")
            .expect("test");

        let contract = generate_bootstrap_contract(dir.path()).expect("bootstrap");
        assert_eq!(contract.status, BootstrapStatus::Ready);
        assert_eq!(contract.repo_class, RepoClass::PythonOnly);
        assert_eq!(contract.primary_language.as_deref(), Some("Python"));
        assert!(contract.test_commands.contains(&"pytest -q".to_string()));
        assert_eq!(contract.contract_sha256.len(), 64);
    }

    #[test]
    fn classifies_multi_language_repo() {
        let dir = tempdir().expect("tempdir");
        fs::create_dir_all(dir.path().join("tests")).expect("tests");
        fs::write(dir.path().join("pyproject.toml"), "[project]\nname='poly'\n").expect("toml");
        fs::write(dir.path().join("package.json"), "{\"name\":\"poly\"}\n").expect("pkg");
        fs::write(dir.path().join("api.py"), "x = 1\n").expect("py");
        fs::write(dir.path().join("web.js"), "console.log(1);\n").expect("js");

        let contract = generate_bootstrap_contract(dir.path()).expect("bootstrap");
        assert_eq!(contract.status, BootstrapStatus::Ready);
        assert_eq!(contract.repo_class, RepoClass::MultiLanguage);
        assert!(contract.package_managers.contains(&"pip".to_string()));
        assert!(contract.package_managers.contains(&"npm".to_string()));
    }

    #[test]
    fn classifies_no_test_suite_repo() {
        let dir = tempdir().expect("tempdir");
        fs::write(dir.path().join("tool.py"), "print('hi')\n").expect("py");

        let contract = generate_bootstrap_contract(dir.path()).expect("bootstrap");
        assert_eq!(contract.status, BootstrapStatus::Ready);
        assert_eq!(contract.repo_class, RepoClass::NoTestSuite);
        assert!(!contract.has_test_suite);
    }

    #[test]
    fn classifies_monorepo() {
        let dir = tempdir().expect("tempdir");
        fs::create_dir_all(dir.path().join("packages/alpha/tests")).expect("alpha");
        fs::create_dir_all(dir.path().join("packages/beta/tests")).expect("beta");
        fs::write(dir.path().join("packages/alpha/lib.py"), "a = 1\n").expect("a");
        fs::write(dir.path().join("packages/beta/lib.py"), "b = 2\n").expect("b");

        let contract = generate_bootstrap_contract(dir.path()).expect("bootstrap");
        assert_eq!(contract.status, BootstrapStatus::Ready);
        assert_eq!(contract.repo_class, RepoClass::Monorepo);
        assert_eq!(contract.workspace_members.len(), 2);
    }

    #[test]
    fn fails_safely_on_empty_or_conflicting_repos() {
        let empty = tempdir().expect("empty");
        fs::write(empty.path().join("README.md"), "# docs only\n").expect("md");
        let unsupported = generate_bootstrap_contract(empty.path()).expect("bootstrap");
        assert_eq!(unsupported.status, BootstrapStatus::Unsupported);
        assert_eq!(unsupported.repo_class, RepoClass::Unsupported);

        let conflict = tempdir().expect("conflict");
        fs::create_dir_all(conflict.path().join("tests")).expect("tests");
        fs::write(conflict.path().join("app.py"), "x = 1\n").expect("py");
        fs::write(conflict.path().join("uv.lock"), "").expect("uv");
        fs::write(conflict.path().join("poetry.lock"), "").expect("poetry");
        let amb = generate_bootstrap_contract(conflict.path()).expect("bootstrap");
        assert_eq!(amb.status, BootstrapStatus::Ambiguous);
    }
}
