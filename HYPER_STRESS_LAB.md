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
- Pull-request benchmark job for 50,000 and 100,000 synthetic files.

## Run tests
```powershell
python -m pip install -e ".[dev]"
python -m pytest tests/hyper_stress_lab -q
```

## Run scale benchmarks locally
```powershell
python scripts/hyper_stress_lab/benchmark_massive_repo.py --sizes 1000
python scripts/hyper_stress_lab/benchmark_massive_repo.py --sizes 10000
python scripts/hyper_stress_lab/benchmark_massive_repo.py --sizes 50000
python scripts/hyper_stress_lab/benchmark_massive_repo.py --sizes 100000
```

Large runs can consume substantial disk, time, and memory. Start with 1k and 10k;
run 50k and 100k only on a machine with sufficient resources. Each run uses a
temporary directory and cleans it up afterward.

The `Hyper Stress Benchmarks` GitHub Actions workflow runs the 50k/100k synthetic
scales on relevant pull-request changes. Each scale runs in a separate Python
process so retained allocator memory from the smaller run does not contaminate the
larger run's baseline. Both raw JSON reports are uploaded as one artifact. The
workflow is a measurement job, not a release gate or a production capacity guarantee.

## Metrics and limitations
The JSON report records:
- Commit SHA, Python version, platform and machine architecture.
- Candidate/indexed/skipped files and truncation status.
- Generation, indexing wall-clock and process CPU time.
- Files indexed per second.
- RSS before, sampled peak during, and after indexing.
- Python-traced peak allocations.

RSS is sampled every 10 ms; a very short peak between samples can be missed.
Python `tracemalloc` does not measure all native allocations. Compare runs on
the same machine, Python version, commit, and benchmark arguments.

The indexer defaults to a 10,000-file cap. Passing a larger max_files raises the
indexing cap for an experiment, but does not prove bounded memory or distributed
scale. Discovery currently inventories candidate files before applying the index
cap; the benchmark exposes that cost rather than concealing it.

## Evidence requirements
Record commit SHA, Python version, machine details, benchmark arguments, raw JSON,
and exit status. Never label an unexecuted scale level as passed.
