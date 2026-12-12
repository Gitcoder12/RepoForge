#!/usr/bin/env python3
"""Read-only QUASAR clone, file inventory and safe static parsing for a repo fleet."""
from __future__ import annotations
import ast, base64, json, os, re, shutil, subprocess, sys, tomllib
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from repoforge.quasar import QuasarEngine
WORK=Path(os.environ.get("QUASAR_FLEET_WORK","/tmp/quasar-fleet"))
OUT=Path(os.environ.get("QUASAR_FLEET_OUT","fleet-results"))
MANIFEST=ROOT/"config"/"fleet-repositories.json"
MODULE_EXTS={".py",".pyi",".js",".jsx",".mjs",".cjs",".ts",".tsx",".go",".rs",".java",".kt",".kts",".cs",".c",".h",".cc",".cpp",".hpp",".rb",".php",".swift",".dart",".scala",".sh",".ps1"}
TEST_PARTS={"test","tests","__tests__","spec","specs"}
def stamp(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def log(message):
    line=f"[{stamp()}] {message}"
    print(line,flush=True)
    with (OUT/"progress.log").open("a",encoding="utf-8") as f: f.write(line+"\n")
def parse_file(path):
    ext=path.suffix.lower()
    if ext not in {".py",".json",".toml"}: return {"status":"discovered_not_parsed"}
    try:
        if path.stat().st_size>2_000_000: return {"status":"skipped_size_limit"}
        data=path.read_text(encoding="utf-8-sig")
        if ext==".py": ast.parse(data,filename=str(path))
        elif ext==".json":
            try:
                json.loads(data)
            except json.JSONDecodeError:
                if re.search(r"(^|\s)//|/\*|,\s*[}\]]", data):
                    return {"status":"skipped_jsonc","reason":"JSONC comments or trailing commas; requires a JSONC-aware parser"}
                raise
        else: tomllib.loads(data)
        return {"status":"pass"}
    except (UnicodeDecodeError,SyntaxError,ValueError,OSError) as exc:
        return {"status":"fail","error":f"{type(exc).__name__}: {exc}"[:500]}
def main():
    OUT.mkdir(parents=True,exist_ok=True); WORK.mkdir(parents=True,exist_ok=True)
    for n in ("progress.log","file-inventory.jsonl","module-checks.jsonl"): (OUT/n).write_text("",encoding="utf-8")
    repos=json.loads(MANIFEST.read_text(encoding="utf-8"))["repositories"]
    summary={"schema_version":"1.0","started_at":stamp(),"repositories_total":len(repos),"repositories":[],"runtime_tests_executed":False,
    "runtime_test_note":"No repository-controlled tests, builds, installers or package hooks are executed in this stage. They require reviewed commands in a hardened per-repository sandbox."}
    for i,repo in enumerate(repos,1):
        name=repo["name"]; dest=WORK/name
        rec={"name":name,"full_name":repo["full_name"],"archived":repo["archived"],"clone_status":"pending","files":0,"modules":0,"test_candidates":0,"parse_pass":0,"parse_fail":0}
        log(f"REPOSITORY {i}/{len(repos)} CLONING {repo['full_name']}")
        try:
            if dest.exists(): shutil.rmtree(dest)
            git_env=os.environ.copy()
            fleet_token=git_env.get("QUASAR_FLEET_TOKEN","").strip()
            if fleet_token:
                auth=base64.b64encode(f"x-access-token:{fleet_token}".encode()).decode()
                git_env["GIT_CONFIG_COUNT"]="1"
                git_env["GIT_CONFIG_KEY_0"]="http.https://github.com/.extraheader"
                git_env["GIT_CONFIG_VALUE_0"]=f"AUTHORIZATION: basic {auth}"
            p=subprocess.run(["git","clone","--depth","1","--single-branch","--branch",repo["default_branch"],repo["clone_url"],str(dest)],capture_output=True,text=True,timeout=1200,env=git_env)
            if p.returncode:
                rec["clone_status"]="failed"; rec["error"]=(p.stderr or p.stdout)[-2000:]
                log(f"CLONE_FAILED {name}: {rec['error'][-300:]}")
                summary["repositories"].append(rec); continue
            rec["clone_status"]="success"; log(f"CLONED {name}; QUASAR scan starting")
            rec["quasar"]=QuasarEngine(dest,max_files=200000,max_file_bytes=20000000,max_depth=30).run()
            for current,dirs,files in os.walk(dest,followlinks=False):
                dirs[:]=sorted(d for d in dirs if d not in {".git",".venv","venv","node_modules","__pycache__",".pytest_cache",".mypy_cache",".ruff_cache","dist","build","target",".next",".nuxt"} and not (Path(current)/d).is_symlink())
                for filename in sorted(files):
                    path=Path(current)/filename
                    if path.is_symlink() or not path.is_file(): continue
                    rel=path.relative_to(dest).as_posix(); ext=path.suffix.lower()
                    module=ext in MODULE_EXTS
                    test=any(part.lower() in TEST_PARTS for part in Path(rel).parts) or filename.lower().startswith(("test_","spec_"))
                    rec["files"]+=1; rec["modules"]+=int(module); rec["test_candidates"]+=int(test)
                    with (OUT/"file-inventory.jsonl").open("a",encoding="utf-8") as f:
                        f.write(json.dumps({"repository":name,"path":rel,"bytes":path.stat().st_size,"module":module,"test_candidate":test})+"\n")
                    if module: log(f"  [MODULE] {name}/{rel}")
                    if module or ext in {".json",".toml"}:
                        check=parse_file(path)
                        with (OUT/"module-checks.jsonl").open("a",encoding="utf-8") as f: f.write(json.dumps({"repository":name,"path":rel,**check})+"\n")
                        rec["parse_pass"]+=check["status"]=="pass"; rec["parse_fail"]+=check["status"]=="fail"
                        if check["status"]=="fail": log(f"  [STATIC_FAIL] {name}/{rel}: {check.get('error')}")
            rec["status"]="static_findings" if rec["quasar"]["findings"] or rec["parse_fail"] else "static_checks_passed"
            log(f"REPOSITORY {i}/{len(repos)} COMPLETE {name}: files={rec['files']} modules={rec['modules']} tests_found={rec['test_candidates']} parse_fail={rec['parse_fail']} quasar_score={rec['quasar']['quality_score']}")
        except Exception as exc:
            rec["status"]="audit_error"; rec["error"]=f"{type(exc).__name__}: {exc}"[:2000]; log(f"AUDIT_ERROR {name}: {rec['error']}")
        summary["repositories"].append(rec)
    summary["completed_at"]=stamp()
    for key,fn in [("repositories_cloned",lambda x:x["clone_status"]=="success"),("repositories_failed",lambda x:x["clone_status"]!="success")]:
        summary[key]=sum(fn(x) for x in summary["repositories"])
    for key,field in [("files_inventoried","files"),("modules_discovered","modules"),("test_candidates_discovered","test_candidates"),("static_parse_failures","parse_fail")]:
        summary[key]=sum(x[field] for x in summary["repositories"])
    (OUT/"fleet-summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    log(f"FLEET COMPLETE cloned={summary['repositories_cloned']}/{len(repos)} files={summary['files_inventoried']} modules={summary['modules_discovered']} parse_failures={summary['static_parse_failures']}")
    return 0
if __name__=="__main__": raise SystemExit(main())
