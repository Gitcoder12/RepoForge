"""Generate and benchmark synthetic repositories with RepoForge's indexer."""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import threading
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

import psutil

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


class PeakRSS:
    """Sample process RSS while the indexing operation is running."""

    def __init__(self, interval: float = 0.01) -> None:
        self._process = psutil.Process()
        self._interval = interval
        self._stop = threading.Event()
        self.peak_bytes = self._process.memory_info().rss
        self._thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                self.peak_bytes = max(self.peak_bytes, self._process.memory_info().rss)
            except psutil.Error:
                return

    def __enter__(self) -> "PeakRSS":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()
        try:
            self.peak_bytes = max(self.peak_bytes, self._process.memory_info().rss)
        except psutil.Error:
            pass


def benchmark(size: int) -> dict[str, int | float | bool]:
    with tempfile.TemporaryDirectory(prefix="repoforge-hyper-stress-") as temporary:
        root = Path(temporary) / "synthetic-repository"
        root.mkdir()
        generation_started = time.perf_counter()
        generate_repository(root, size)
        generation_seconds = time.perf_counter() - generation_started

        process = psutil.Process()
        rss_before = process.memory_info().rss
        tracemalloc.start()
        wall_started = time.perf_counter()
        cpu_started = time.process_time()
        with PeakRSS() as rss:
            result = CodebaseIndexer(root, max_files=size).build()
        indexing_seconds = time.perf_counter() - wall_started
        cpu_seconds = time.process_time() - cpu_started
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss_after = process.memory_info().rss

        indexed = result["summary"]["indexed_files"]
        return {
            "requested_files": size,
            "candidate_files": result["summary"]["candidate_files"],
            "indexed_files": indexed,
            "skipped_files": result["summary"]["skipped_files"],
            "truncated": result["summary"]["truncated"],
            "generation_seconds": round(generation_seconds, 4),
            "indexing_seconds": round(indexing_seconds, 4),
            "cpu_seconds": round(cpu_seconds, 4),
            "files_per_second": round(indexed / indexing_seconds, 2)
            if indexing_seconds > 0 else 0.0,
            "rss_before_indexing_bytes": rss_before,
            "rss_peak_during_indexing_bytes": rss.peak_bytes,
            "rss_after_indexing_bytes": rss_after,
            "python_peak_traced_bytes": peak_bytes,
            "complete": indexed == size and not result["summary"]["truncated"],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1_000, 10_000])
    args = parser.parse_args()
    if any(size < 1 for size in args.sizes):
        parser.error("all sizes must be positive integers")
    report = {
        "benchmark": "repoforge-massive-repository-v2",
        "commit_sha": os.environ.get("GITHUB_SHA"),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "results": [benchmark(size) for size in args.sizes],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
