# RepoForge — Hyper Stress Lab

## Purpose
A reproducible benchmark suite for repository indexing at increasing scales.
All source repositories are synthetic and created inside temporary directories.
The benchmark never writes to the repository being analyzed.

## Current coverage
- 1,000-file Python repository indexing regression.
- Explicit file-cap and deterministic truncation checks.
- Generated/vendor directory exclusion checks.
- Standalone scaling benchmark with configurable file counts.

## Run tests
```powershell
python -m pip install -e ".[dev]"
python -m pytest tests/hyper_stress_lab -q
```

## Run scale benchmarks
```powershell
python scripts/hyper_stress_lab/benchmark_massive_repo.py --sizes 1000 10000
python scripts/hyper_stress_lab/benchmark_massive_repo.py --sizes 50000 100000
```

Large runs can consume substantial disk, time, and memory. Start with 1k and 10k;
run 50k and 100k only on a machine with sufficient resources. Each run uses a
temporary directory and cleans it up afterward.

## Metrics and limitations
The JSON report records candidate/indexed/skipped files, truncation status,
generation time, indexing time, throughput, and Python-traced peak allocations.
Python tracemalloc does not measure all native allocations or total process RSS.
Compare runs on the same machine, Python version, and commit.

The indexer defaults to a 10,000-file cap. Passing a larger max_files raises the
indexing cap for an experiment, but does not prove bounded memory or distributed
scale. Discovery currently inventories candidate files before applying the index
cap; the benchmark exposes that cost rather than concealing it.

## Evidence requirements
Record commit SHA, Python version, machine details, benchmark arguments, raw JSON,
and exit status. Never label an unexecuted scale level as passed.
