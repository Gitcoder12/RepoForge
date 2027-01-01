//! Compiled JSON CLI bridge for `forge-scanner`.

use forge_scanner::bootstrap::generate_bootstrap_contract;
use forge_scanner::hasher::sha256_tree;
use forge_scanner::policy::{evaluate_path_policy, PolicyCheckpoint};
use forge_scanner::{scan_repository, ScanConfig};
use std::env;
use std::process::ExitCode;

fn parse_checkpoint(raw: &str) -> PolicyCheckpoint {
    match raw.to_ascii_lowercase().as_str() {
        "intent" => PolicyCheckpoint::Intent,
        "plan" => PolicyCheckpoint::Plan,
        "approval" => PolicyCheckpoint::Approval,
        "output" => PolicyCheckpoint::Output,
        _ => PolicyCheckpoint::ToolCall,
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!(
            "Usage:\n  forge-scanner scan <repo_path>\n  forge-scanner bootstrap <repo_path>\n  forge-scanner hash-tree <repo_path>\n  forge-scanner check-path <rel_path> [checkpoint] [prefix1,prefix2]"
        );
        return ExitCode::from(2);
    }

    let cmd = args[1].as_str();
    let target = args[2].as_str();

    match cmd {
        "scan" => match scan_repository(target, &ScanConfig::default()) {
            Ok(report) => {
                println!(
                    "{}",
                    serde_json::to_string(&report).unwrap_or_else(|_| "{}".to_string())
                );
                ExitCode::SUCCESS
            }
            Err(err) => {
                eprintln!("{err}");
                ExitCode::FAILURE
            }
        },
        "bootstrap" => match generate_bootstrap_contract(target) {
            Ok(contract) => {
                println!(
                    "{}",
                    serde_json::to_string(&contract).unwrap_or_else(|_| "{}".to_string())
                );
                ExitCode::SUCCESS
            }
            Err(err) => {
                eprintln!("{err}");
                ExitCode::FAILURE
            }
        },
        "hash-tree" => match sha256_tree(target, ScanConfig::default().max_file_bytes) {
            Ok((tree_sha256, file_count)) => {
                let out = serde_json::json!({
                    "tree_sha256": tree_sha256,
                    "file_count": file_count,
                });
                println!("{out}");
                ExitCode::SUCCESS
            }
            Err(err) => {
                eprintln!("{err}");
                ExitCode::FAILURE
            }
        },
        "check-path" => {
            let checkpoint = args
                .get(3)
                .map_or(PolicyCheckpoint::ToolCall, |s| parse_checkpoint(s));
            let prefixes_owned: Vec<String> = args
                .get(4)
                .map(|s| {
                    s.split(',')
                        .map(str::trim)
                        .filter(|p| !p.is_empty())
                        .map(ToString::to_string)
                        .collect()
                })
                .unwrap_or_default();
            let prefix_refs: Vec<&str> = prefixes_owned.iter().map(String::as_str).collect();
            let eval = evaluate_path_policy(
                target,
                checkpoint,
                if args.len() >= 5 {
                    Some(prefix_refs.as_slice())
                } else {
                    None
                },
            );
            println!(
                "{}",
                serde_json::to_string(&eval).unwrap_or_else(|_| "{}".to_string())
            );
            ExitCode::SUCCESS
        }
        other => {
            eprintln!("unknown subcommand: {other}");
            ExitCode::from(2)
        }
    }
}
