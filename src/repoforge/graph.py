"""Read-only multi-language repository knowledge graph and deterministic impact analyzer.

Parses Python via stdlib `ast` (always available) and Rust / TypeScript / JavaScript
via optional `tree-sitter` adapters with a deterministic zero-dependency structural
fallback. Caches per-file parse results keyed by SHA-256 content hash so incremental
re-indexing skips unchanged files.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import tempfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.blacksmith import SKIP_DIRS

GRAPH_SCHEMA_VERSION = "1.0"
DEFAULT_MAX_FILES = 20_000
DEFAULT_MAX_FILE_BYTES = 1_000_000

_LANGUAGE_BY_EXT: dict[str, str] = {
    ".py": "python",
    ".rs": "rust",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".c": "cpp",
    ".h": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cu": "cuda",
    ".cuh": "cuda",
}

_CPP_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*["<]([^">]+)[">]', re.MULTILINE)
_CPP_TYPE_RE = re.compile(
    r"^\s*(?:template\s*<[^>]*>\s*)?(?:class|struct|enum(?:\s+class)?|namespace)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)
_CPP_CUDA_KERNEL_RE = re.compile(
    r"\b(?:__global__|__device__|__host__)\s+(?:(?:__global__|__device__|__host__|static|inline|extern\s+\"C\")\s+)*"
    r"[A-Za-z_][A-Za-z0-9_:<>*&\s]*?\b([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    re.MULTILINE,
)
_CPP_FN_RE = re.compile(
    r"^\s*(?:extern\s+\"C\"\s+)?(?:static\s+|inline\s+|virtual\s+|constexpr\s+|explicit\s+)*"
    r"(?:const\s+)?(?:unsigned\s+|signed\s+)?"
    r"[A-Za-z_][A-Za-z0-9_:<>*&]*(?:\s+[*&]+|\s+)([A-Za-z_][A-Za-z0-9_]*)\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{",
    re.MULTILINE,
)
_CPP_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:<<<[^>]+>>>)?\s*\(")

_RUST_DEF_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?"
    r"(?:fn|struct|enum|trait|mod|type)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)
_RUST_USE_RE = re.compile(
    r"^\s*(?:pub\s+)?use\s+([A-Za-z0-9_:{}*,\s]+);",
    re.MULTILINE,
)
_RUST_MOD_RE = re.compile(r"^\s*(?:pub\s+)?mod\s+([A-Za-z_][A-Za-z0-9_]*)\s*;", re.MULTILINE)
_RUST_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")

_JS_DEF_RE = re.compile(
    r"(?:export\s+(?:default\s+)?)?(?:async\s+)?"
    r"(?:function|class|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)"
    r"|(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s*)?\(",
    re.MULTILINE,
)
_JS_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[^'"]+?\s+from\s+)?|export\s+[^'"]+?\s+from\s+|require\s*\()\s*['"]([^'"]+)['"]""",
    re.MULTILINE,
)
_JS_CALL_RE = re.compile(r"\b([A-Za-z_$][A-Za-z0-9_$]*)\s*\(")
_CALL_KEYWORDS = frozenset(
    {
        "if",
        "for",
        "while",
        "switch",
        "catch",
        "return",
        "sizeof",
        "match",
        "super",
        "print",
        "len",
        "str",
        "int",
        "float",
        "bool",
        "list",
        "dict",
        "set",
        "tuple",
        "range",
        "isinstance",
        "enumerate",
        "zip",
        "sorted",
        "any",
        "all",
        "min",
        "max",
        "sum",
        "open",
    }
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_test_path(rel_path: str) -> bool:
    p = Path(rel_path)
    name = p.name.casefold()
    parts = {part.casefold() for part in p.parts}
    if "tests" in parts or "__tests__" in parts or "test" in parts:
        return True
    if name.startswith("test_") or name.endswith(
        ("_test.py", "_test.rs", "_test.cpp", "_test.cc", "_test.cu", "_test.c")
    ):
        return True
    return ".test." in name or ".spec." in name


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-graph-", suffix=".json", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _try_treesitter_parse(language: str, source_bytes: bytes) -> dict[str, Any] | None:
    """Use optional `tree_sitter` bindings when installed; return None otherwise."""
    try:
        import tree_sitter  # type: ignore[import-not-found]
    except ImportError:
        return None

    lang_module_map = {
        "rust": ("tree_sitter_rust", "language"),
        "javascript": ("tree_sitter_javascript", "language"),
        "typescript": ("tree_sitter_typescript", "language_typescript"),
    }
    spec = lang_module_map.get(language)
    if spec is None:
        return None
    mod_name, attr_name = spec
    try:
        lang_mod = __import__(mod_name)
        lang_fn = getattr(lang_mod, attr_name)
        ts_lang = tree_sitter.Language(lang_fn())
        parser = tree_sitter.Parser(ts_lang)
        tree = parser.parse(source_bytes)
    except Exception:
        return None

    symbols: list[str] = []
    imports: list[str] = []
    call_hints: list[str] = []
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        ntype = node.type
        if ntype in {
            "function_item",
            "struct_item",
            "enum_item",
            "trait_item",
            "function_declaration",
            "class_declaration",
            "interface_declaration",
            "type_alias_declaration",
        }:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                symbols.append(
                    source_bytes[name_node.start_byte : name_node.end_byte].decode(
                        "utf-8", errors="ignore"
                    )
                )
        elif ntype in {"use_declaration", "import_statement"}:
            text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="ignore")
            imports.append(text.strip())
        elif ntype in {"call_expression"}:
            fn_node = node.child_by_field_name("function")
            if fn_node is not None:
                text = source_bytes[fn_node.start_byte : fn_node.end_byte].decode(
                    "utf-8", errors="ignore"
                )
                short = text.rsplit(".", 1)[-1].rsplit("::", 1)[-1]
                if short and short not in _CALL_KEYWORDS:
                    call_hints.append(short)
        stack.extend(reversed(node.children))

    return {
        "parser": "tree-sitter",
        "symbols": sorted(set(symbols)),
        "imports": sorted(set(imports)),
        "call_hints": sorted(set(call_hints))[:100],
        "parse_error": None,
    }


def _parse_python(source: str) -> dict[str, Any]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as exc:
        detail = (
            f"SyntaxError line {exc.lineno}: {exc.msg}"
            if isinstance(exc, SyntaxError)
            else f"ValueError: {exc}"
        )
        return {
            "parser": "ast",
            "symbols": [],
            "imports": [],
            "call_hints": [],
            "parse_error": detail,
        }

    symbols: set[str] = set()
    imports: set[str] = set()
    call_hints: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level
            base = node.module or ""
            if base:
                imports.add(f"{prefix}{base}")
            for alias in node.names:
                if alias.name != "*":
                    combined = f"{prefix}{base}.{alias.name}" if base else f"{prefix}{alias.name}"
                    imports.add(combined)
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id not in _CALL_KEYWORDS:
                call_hints.add(fn.id)
            elif isinstance(fn, ast.Attribute) and fn.attr not in _CALL_KEYWORDS:
                call_hints.add(fn.attr)

    return {
        "parser": "ast",
        "symbols": sorted(symbols),
        "imports": sorted(imports),
        "call_hints": sorted(call_hints)[:120],
        "parse_error": None,
    }


def _parse_rust(source: str, source_bytes: bytes) -> dict[str, Any]:
    ts_res = _try_treesitter_parse("rust", source_bytes)
    if ts_res is not None:
        return ts_res

    symbols = sorted(set(_RUST_DEF_RE.findall(source)))
    imports: set[str] = set()
    for match in _RUST_USE_RE.findall(source):
        cleaned = match.strip()
        if cleaned:
            imports.add(cleaned)
    for mod_name in _RUST_MOD_RE.findall(source):
        imports.add(f"mod::{mod_name}")
    calls = sorted(
        {m for m in _RUST_CALL_RE.findall(source) if m not in _CALL_KEYWORDS and m not in symbols}
    )[:120]
    return {
        "parser": "regex-fallback",
        "symbols": symbols,
        "imports": sorted(imports),
        "call_hints": calls,
        "parse_error": None,
    }


def _parse_js_ts(language: str, source: str, source_bytes: bytes) -> dict[str, Any]:
    ts_res = _try_treesitter_parse(language, source_bytes)
    if ts_res is not None:
        return ts_res

    symbols = sorted({g for pair in _JS_DEF_RE.findall(source) for g in pair if g})
    imports = sorted(set(_JS_IMPORT_RE.findall(source)))
    calls = sorted(
        {m for m in _JS_CALL_RE.findall(source) if m not in _CALL_KEYWORDS and m not in symbols}
    )[:120]
    return {
        "parser": "regex-fallback",
        "symbols": symbols,
        "imports": imports,
        "call_hints": calls,
        "parse_error": None,
    }


def _parse_cpp_cuda(source: str) -> dict[str, Any]:
    symbols: set[str] = set()
    for match in _CPP_TYPE_RE.findall(source):
        if match and match not in _CALL_KEYWORDS:
            symbols.add(match)
    for match in _CPP_CUDA_KERNEL_RE.findall(source):
        if match and match not in _CALL_KEYWORDS:
            symbols.add(match)
    for match in _CPP_FN_RE.findall(source):
        if match and match not in _CALL_KEYWORDS:
            symbols.add(match)
    imports = sorted({m.strip() for m in _CPP_INCLUDE_RE.findall(source) if m.strip()})
    calls = sorted(
        {m for m in _CPP_CALL_RE.findall(source) if m not in _CALL_KEYWORDS and m not in symbols}
    )[:120]
    return {
        "parser": "regex-fallback",
        "symbols": sorted(symbols),
        "imports": imports,
        "call_hints": calls,
        "parse_error": None,
    }


def _parse_source(language: str, raw: bytes) -> dict[str, Any]:
    text = raw.decode("utf-8", errors="replace")
    if language == "python":
        return _parse_python(text)
    if language == "rust":
        return _parse_rust(text, raw)
    if language in {"cpp", "cuda"}:
        return _parse_cpp_cuda(text)
    return _parse_js_ts(language, text, raw)


class RepoKnowledgeGraph:
    """Incremental multi-language knowledge graph and deterministic impact analyzer."""

    def __init__(
        self,
        repo_path: str | Path,
        *,
        cache_path: str | Path | None = None,
        max_files: int = DEFAULT_MAX_FILES,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    ) -> None:
        self.repo_path = Path(repo_path).expanduser().resolve()
        if not self.repo_path.is_dir():
            raise ValueError(f"repository path must be an existing directory: {repo_path}")
        self.cache_path = Path(cache_path).expanduser().resolve() if cache_path else None
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes

    def _load_cache(self) -> dict[str, dict[str, Any]]:
        if self.cache_path is None or not self.cache_path.is_file():
            return {}
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(payload, dict) or payload.get("schema_version") != GRAPH_SCHEMA_VERSION:
            return {}
        nodes = payload.get("nodes")
        return nodes if isinstance(nodes, dict) else {}

    def _discover_source_files(self) -> tuple[list[tuple[str, str, Path]], int]:
        discovered: list[tuple[str, str, Path]] = []
        skipped = 0
        for current, dirs, files in os.walk(self.repo_path, topdown=True, followlinks=False):
            current_path = Path(current)
            dirs[:] = sorted(
                d for d in dirs if d not in SKIP_DIRS and not (current_path / d).is_symlink()
            )
            for name in sorted(files):
                path = current_path / name
                if path.is_symlink() or not path.is_file():
                    continue
                lang = _LANGUAGE_BY_EXT.get(path.suffix.casefold())
                if lang is None:
                    continue
                try:
                    if path.stat().st_size > self.max_file_bytes:
                        skipped += 1
                        continue
                except OSError:
                    skipped += 1
                    continue
                rel = path.relative_to(self.repo_path).as_posix()
                discovered.append((rel, lang, path))
                if len(discovered) >= self.max_files:
                    return discovered, skipped
        return discovered, skipped

    @staticmethod
    def _build_module_lookup(nodes: dict[str, dict[str, Any]]) -> dict[str, str]:
        lookup: dict[str, str] = {}
        for rel in sorted(nodes):
            p = Path(rel)
            stem_no_ext = p.with_suffix("").as_posix()
            lookup[rel] = rel
            lookup[stem_no_ext] = rel
            if p.suffix == ".py":
                dotted = stem_no_ext.replace("/", ".")
                lookup[dotted] = rel
                if dotted.startswith("src."):
                    lookup[dotted[4:]] = rel
                if p.name == "__init__.py" and p.parent.as_posix() != ".":
                    pkg_dotted = p.parent.as_posix().replace("/", ".")
                    lookup[pkg_dotted] = rel
                    if pkg_dotted.startswith("src."):
                        lookup[pkg_dotted[4:]] = rel
            elif p.suffix == ".rs":
                rs_mod = stem_no_ext.replace("/", "::")
                lookup[rs_mod] = rel
                if rs_mod.startswith("src::"):
                    lookup[rs_mod[5:]] = rel
                    lookup[f"crate::{rs_mod[5:]}"] = rel
                lookup[p.stem] = lookup.get(p.stem, rel)
            elif p.suffix.casefold() in {".h", ".hpp", ".cuh"}:
                lookup[p.name] = lookup.get(p.name, rel)
                if rel.startswith("include/"):
                    lookup[rel[len("include/") :]] = rel
                if rel.startswith("src/"):
                    lookup[rel[len("src/") :]] = rel
        return lookup

    @staticmethod
    def _resolve_import(
        source_rel: str,
        language: str,
        imp: str,
        lookup: dict[str, str],
        all_paths: set[str],
    ) -> str | None:
        if language == "python":
            if imp.startswith("."):
                dots = len(imp) - len(imp.lstrip("."))
                remainder = imp[dots:]
                base_parts = list(Path(source_rel).parent.parts)
                up = dots - 1
                if up > len(base_parts):
                    return None
                anchor = base_parts[: len(base_parts) - up] if up else base_parts
                rel_parts = [*anchor, *([p for p in remainder.split(".") if p])]
                candidate = ".".join(rel_parts)
                if candidate in lookup:
                    return lookup[candidate]
                if len(rel_parts) > 1 and ".".join(rel_parts[:-1]) in lookup:
                    return lookup[".".join(rel_parts[:-1])]
                return None
            if imp in lookup:
                return lookup[imp]
            if "." in imp:
                parent = imp.rsplit(".", 1)[0]
                if parent in lookup:
                    return lookup[parent]
            return None

        if language in {"javascript", "typescript"}:
            if imp.startswith("."):
                parent_dir = Path(source_rel).parent
                resolved = os.path.normpath((parent_dir / imp).as_posix()).replace("\\", "/")
                for suffix in (
                    "",
                    ".ts",
                    ".tsx",
                    ".js",
                    ".jsx",
                    ".mjs",
                    ".cjs",
                    "/index.ts",
                    "/index.js",
                ):
                    cand = f"{resolved}{suffix}"
                    if cand in all_paths:
                        return cand
            return lookup.get(imp)

        if language == "rust":
            cleaned = imp.replace("use ", "").rstrip(";").strip()
            if cleaned.startswith("mod::"):
                mod_name = cleaned.split("::", 1)[1]
                parent = Path(source_rel).parent
                for cand in (
                    (parent / f"{mod_name}.rs").as_posix(),
                    (parent / mod_name / "mod.rs").as_posix(),
                ):
                    if cand in all_paths:
                        return cand
            cleaned_base = cleaned.split("{", 1)[0].rstrip(":")
            for cand_key in (cleaned_base, cleaned_base.rsplit("::", 1)[0]):
                if cand_key in lookup:
                    return lookup[cand_key]
            return None

        if language in {"cpp", "cuda"}:
            cleaned = imp.strip().replace("\\", "/")
            if not cleaned:
                return None
            parent_dir = Path(source_rel).parent
            rel_candidate = os.path.normpath((parent_dir / cleaned).as_posix()).replace("\\", "/")
            for cand in (rel_candidate, cleaned, f"include/{cleaned}", f"src/{cleaned}"):
                if cand in all_paths:
                    return cand
            return lookup.get(cleaned) or lookup.get(Path(cleaned).name)
        return None

    def build(self) -> dict[str, Any]:
        """Build or incrementally refresh the knowledge graph and optionally save cache."""
        cached_nodes = self._load_cache()
        discovered, skipped = self._discover_source_files()

        nodes: dict[str, dict[str, Any]] = {}
        cache_hits = 0
        parsed_files = 0
        parse_errors = 0

        for rel, lang, full_path in discovered:
            try:
                raw = full_path.read_bytes()
            except OSError:
                skipped += 1
                continue
            digest = _sha256_bytes(raw)
            prev = cached_nodes.get(rel)
            if (
                isinstance(prev, dict)
                and prev.get("sha256") == digest
                and prev.get("language") == lang
            ):
                nodes[rel] = prev
                cache_hits += 1
            else:
                parsed = _parse_source(lang, raw)
                nodes[rel] = {
                    "path": rel,
                    "language": lang,
                    "sha256": digest,
                    "is_test": _is_test_path(rel),
                    **parsed,
                }
                parsed_files += 1
            if nodes[rel].get("parse_error"):
                parse_errors += 1

        all_paths = set(nodes)
        lookup = self._build_module_lookup(nodes)
        edges: list[dict[str, str]] = []
        seen_edges: set[tuple[str, str, str]] = set()

        # Import edges
        for rel in sorted(nodes):
            node = nodes[rel]
            lang = node["language"]
            for imp in node.get("imports", []):
                target = self._resolve_import(rel, lang, imp, lookup, all_paths)
                if target and target != rel:
                    key = (rel, target, "imports")
                    if key not in seen_edges:
                        seen_edges.add(key)
                        edges.append({"source": rel, "target": target, "kind": "imports"})
                    if node["is_test"] and not nodes[target]["is_test"]:
                        tkey = (rel, target, "test_covers")
                        if tkey not in seen_edges:
                            seen_edges.add(tkey)
                            edges.append({"source": rel, "target": target, "kind": "test_covers"})

        # Naming-convention test-to-source edges (for tests referencing modules indirectly)
        non_test_by_stem: dict[str, list[str]] = {}
        for rel, node in nodes.items():
            if not node["is_test"]:
                stem = Path(rel).stem.casefold()
                non_test_by_stem.setdefault(stem, []).append(rel)

        for rel, node in sorted(nodes.items()):
            if not node["is_test"]:
                continue
            stem = Path(rel).stem.casefold()
            candidate_stem = stem
            for prefix in ("test_",):
                if candidate_stem.startswith(prefix):
                    candidate_stem = candidate_stem[len(prefix) :]
            for suffix in ("_test", ".test", ".spec"):
                if candidate_stem.endswith(suffix):
                    candidate_stem = candidate_stem[: -len(suffix)]
            for target in sorted(non_test_by_stem.get(candidate_stem, [])):
                tkey = (rel, target, "test_covers")
                if tkey not in seen_edges:
                    seen_edges.add(tkey)
                    edges.append({"source": rel, "target": target, "kind": "test_covers"})

        edges.sort(key=lambda e: (e["source"], e["target"], e["kind"]))

        languages: dict[str, int] = {}
        total_symbols = 0
        for node in nodes.values():
            languages[node["language"]] = languages.get(node["language"], 0) + 1
            total_symbols += len(node.get("symbols", []))

        graph = {
            "schema_version": GRAPH_SCHEMA_VERSION,
            "generated_at_utc": _utc_now(),
            "repo_path": str(self.repo_path),
            "summary": {
                "total_files": len(nodes),
                "skipped_files": skipped,
                "cache_hits": cache_hits,
                "parsed_files": parsed_files,
                "parse_errors": parse_errors,
                "total_symbols": total_symbols,
                "total_edges": len(edges),
                "languages": dict(sorted(languages.items())),
            },
            "nodes": nodes,
            "edges": edges,
        }
        if self.cache_path is not None:
            _atomic_write_json(self.cache_path, graph)
        return graph

    def analyze_impact(
        self,
        changed_file: str,
        *,
        graph: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Deterministically rank impacted modules and tests for a modified file."""
        data = graph if graph is not None else self.build()
        nodes: dict[str, dict[str, Any]] = data["nodes"]
        edges: list[dict[str, str]] = data["edges"]

        norm = changed_file.replace("\\", "/").lstrip("./")
        if norm not in nodes:
            raise FileNotFoundError(f"File not found in knowledge graph: {changed_file!r}")

        reverse_imports: dict[str, set[str]] = {}
        test_covers_rev: dict[str, set[str]] = {}
        for edge in edges:
            src, tgt, kind = edge["source"], edge["target"], edge["kind"]
            if kind == "imports":
                reverse_imports.setdefault(tgt, set()).add(src)
            elif kind == "test_covers":
                test_covers_rev.setdefault(tgt, set()).add(src)

        # Cycle-safe BFS over reverse import edges
        distances: dict[str, int] = {norm: 0}
        queue: deque[str] = deque([norm])
        while queue:
            current = queue.popleft()
            dist = distances[current]
            for dependent in sorted(reverse_imports.get(current, ())):
                if dependent not in distances:
                    distances[dependent] = dist + 1
                    queue.append(dependent)

        changed_symbols = set(nodes[norm].get("symbols", []))

        impacted_modules: list[dict[str, Any]] = []
        impacted_tests_map: dict[str, dict[str, Any]] = {}

        for path, dist in distances.items():
            if path == norm:
                continue
            node = nodes[path]
            overlap = sorted(changed_symbols & set(node.get("call_hints", [])))
            entry = {
                "path": path,
                "distance": dist,
                "relation": "direct_import" if dist == 1 else "transitive_import",
                "shared_call_hints": overlap,
                "score": round(100.0 / dist + 10.0 * len(overlap), 2),
            }
            if node["is_test"]:
                impacted_tests_map[path] = entry
            else:
                impacted_modules.append(entry)

        # Include test_covers links for the changed file and every impacted module
        for affected_path, dist in list(distances.items()):
            for test_path in sorted(test_covers_rev.get(affected_path, ())):
                test_dist = dist + 1
                overlap = sorted(changed_symbols & set(nodes[test_path].get("call_hints", [])))
                cand = {
                    "path": test_path,
                    "distance": test_dist,
                    "relation": "direct_test" if dist == 0 else "transitive_test",
                    "shared_call_hints": overlap,
                    "score": round(120.0 / test_dist + 10.0 * len(overlap), 2),
                }
                existing = impacted_tests_map.get(test_path)
                if existing is None or cand["score"] > existing["score"]:
                    impacted_tests_map[test_path] = cand

        impacted_modules.sort(key=lambda item: (-item["score"], item["distance"], item["path"]))
        impacted_tests = sorted(
            impacted_tests_map.values(),
            key=lambda item: (-item["score"], item["distance"], item["path"]),
        )

        return {
            "schema_version": GRAPH_SCHEMA_VERSION,
            "changed_file": norm,
            "changed_symbols": sorted(changed_symbols),
            "impacted_modules": impacted_modules,
            "impacted_tests": impacted_tests,
            "total_impacted_modules": len(impacted_modules),
            "total_impacted_tests": len(impacted_tests),
        }
