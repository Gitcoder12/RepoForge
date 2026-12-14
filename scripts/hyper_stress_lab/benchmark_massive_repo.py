"""Generate and benchmark synthetic repositories with RepoForge's indexer."""
from __future__ import annotations

import argparse
import json
import tempfile
import time
import tracemalloc
from pathlib import Path

from repoforge.dictionary import CodebaseIndexer


def generate_repository(root: Path, count: int) -> None:
    for index in range(count):
        shard = root / f"shard_{index // 1000:04d}"
        shard.mkdir(parents=True, exist_ok=True)
        source = (
            f"VALUE_{index} = {index}\n"
            f"\ndef run_{index}():\n"
            f"    return VALUE_{index}\n"
        )
        (shard / f"module_{index:06d}.py").write_text(source, encoding="utf-8")


def benchmark(size: int) -> dict[str, int | float | bool]:
    with tempfile.TemporaryDirectory(prefix="repoforge-hyper-stress-") as temporary:
        root = Path(temporary) / "synthetic-repository"
        root.mkdir()
        generation_started = time.perf_counter()
        generate_repository(root, size)
        generation_seconds = time.perf_counter() - generation_started

        tracemalloc.start()
        started = time.perf_counter()
        result = CodebaseIndexer(root, max_files=size).build()
        indexing_seconds = time.perf_counter() - started
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        indexed = result["summary"]["indexed_files"]
        return {
            "requested_files": size,
            "candidate_files": result["summary"]["candidate_files"],
            "indexed_files": indexed,
            "skipped_files": result["summary"]["skipped_files"],
            "truncated": result["summary"]["truncated"],
            "generation_seconds": round(generation_seconds, 4),
            "indexing_seconds": round(indexing_seconds, 4),
            "files_per_second": round(indexed / indexing_seconds, 2)
            if indexing_seconds > 0 else 0.0,
            "python_peak_traced_bytes": peak_bytes,
            "complete": indexed == size and not result["summary"]["truncated"],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1_000, 10_000])
    args = parser.parse_args()
    if any(size < 1 for size in args.sizes):
        parser.error("all sizes must be positive integers")
    reports = [benchmark(size) for size in args.sizes]
    print(json.dumps({"benchmark": "repoforge-massive-repository-v1", "results": reports}, indent=2))


if __name__ == "__main__":
    main()
