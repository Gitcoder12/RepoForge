# RepoForge V-08 Multi-Class Solve-Rate & Failure Taxonomy Report

- **Generated (UTC):** `2027-01-01T11:23:04.212543+00:00`
- **Benchmark version:** `3.0.0-solve-24`
- **Model:** `groq:openai/gpt-oss-120b`
- **Report SHA-256:** `c6d3c61dfca7c2869d84f81710cbd25b7843cfe6e29cccb6e497278e4f269b31`
- **RF-07.3 Evidence Bundle SHA-256:** `c38b61d5b4c0fcdfefc7b4dc11935f52bc879eb56cf64c18b9aedbe7b42d8015` (`rf08_gate_valid=True`)
- **Reproduce command:** `repoforge solve-bench --model groq:openai/gpt-oss-120b --markdown`

## Headline Metrics (V-01 Separate Reporting)

| Metric | Value | Denominator |
|---|---:|---:|
| **Issue-Resolution Solve Rate** | **0.0%** (0/24) | 24 pre-registered tasks |
| **Bootstrap Rate (`forge-scanner`)** | **100.0%** | 24 repositories |
| **Test-Suite / Oracle Pass Rate** | **0.0%** | 24 repositories |
| **Counts (Pass / Fail / Error / Skip)** | `0 / 0 / 24 / 0` | Zero failures discarded |
| **Total Tokens / Est. Cost** | `0` / `$0.0000` | Wall: `734.071s` |

## Breakdown by V-01 Repository Class

| Repo Class | Tasks | Passed | Failed | Errored | Bootstrap Rate | Solve Rate |
|---|---:|---:|---:|---:|---:|---:|
| `python_only` | 6 | 0 | 0 | 6 | 100.0% | **0.0%** |
| `multi_language` | 6 | 0 | 0 | 6 | 100.0% | **0.0%** |
| `no_test_suite` | 6 | 0 | 0 | 6 | 100.0% | **0.0%** |
| `monorepo` | 6 | 0 | 0 | 6 | 100.0% | **0.0%** |

## V-01 Named Failure-Class Taxonomy

| Failure Class | Count |
|---|---:|
| `BOOTSTRAP_FAILURE` | 0 |
| `DEPENDENCY_OR_ENVIRONMENT` | 24 |
| `NO_VALIDATION_ORACLE` | 0 |
| `TEST_REGRESSION` | 0 |
| `ACCEPTANCE_CRITERION_MISS` | 0 |
| `MULTI_LANGUAGE_COMPLEXITY` | 0 |
| `SCOPE_OR_SAFETY_VIOLATION` | 0 |
| `NONDETERMINISTIC_RESULT` | 0 |
| `TIME_OR_RESOURCE_LIMIT` | 0 |
| `UNSUPPORTED_REPOSITORY` | 0 |

## Per-Task Ledger

| Task ID | Class | Bootstrap | Status | Failure Labels |
|---|---|---|---|---|
| `py-01-safe-div` | `python_only` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `py-02-clamp-discount` | `python_only` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `py-03-paginate` | `python_only` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `py-04-dedupe-order` | `python_only` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `py-05-slugify` | `python_only` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `py-06-merge-counts` | `python_only` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `ml-01-js-sum` | `multi_language` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `ml-02-js-upper` | `multi_language` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `ml-03-js-json-filter` | `multi_language` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `ml-04-js-port-default` | `multi_language` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `ml-05-sh-linecount` | `multi_language` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `ml-06-js-dedupe` | `multi_language` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `nt-01-temp-convert` | `no_test_suite` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `nt-02-factorial` | `no_test_suite` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `nt-03-palindrome` | `no_test_suite` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `nt-04-flatten` | `no_test_suite` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `nt-05-parse-bool` | `no_test_suite` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `nt-06-chunk` | `no_test_suite` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `mono-01-core-tax` | `monorepo` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `mono-02-core-retry` | `monorepo` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `mono-03-core-norm` | `monorepo` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `mono-04-core-window` | `monorepo` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `mono-05-core-version` | `monorepo` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
| `mono-06-core-mask` | `monorepo` | `True` | **ERRORED** | `DEPENDENCY_OR_ENVIRONMENT` |
