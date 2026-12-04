# RepoForge Output Style Standard

Status: Required for all human-readable RepoForge output.

## Purpose

RepoForge reports must make findings, scores, and next actions understandable at a glance. Complexity belongs in the analysis engine, not in the presentation.

## Required format

- Use short, descriptive headings.
- Use flat bullet points for unordered information.
- Use numbered lists only when order matters.
- Keep indentation at zero or one level; prefer zero.
- Put each metric on its own line.
- Keep findings, evidence, and remediation easy to identify.
- Use plain-English explanations and actionable verdicts.
- Preserve long file paths and descriptions; wrap them naturally instead of truncating them.
- Use consistent status markers: `✓` for a clean check, `⚠` for a warning, and `✗` for a critical failure.
- Keep terminal and Markdown reports consistent in structure and terminology.

## Prohibited patterns

- Nested tables or tables used to organize report content.
- Nested bullet lists.
- Deeply indented sections.
- ASCII boxes, decorative frames, or card-like report layouts.
- Dense paragraphs that combine multiple findings.
- Claims that a scan proves the absence of risk.
- Truncated evidence that prevents a developer from locating or understanding a finding.

## Example

```text
RepoForge Upgrade Plan: example-project

Current Score: 54/100 (D)
Target Score:  80/100 (B)
Score Gap:     26 points

Upgrade Options:

FAST
- Fix critical security issues
- Estimated time: 30 minutes
- Projected score: 72/100

Recommended Actions:
1. Restrict agent tool permissions
2. Remove exposed credentials
3. Implement URL validation

Verification:
- Rescan the repository
- Compare previous and new findings
- Report the verified score

Verdict:
Fix critical findings first, then rescan.
```

## Acceptance checks

Every human-readable report must satisfy these checks:

- No nested tables.
- No nested bullet lists.
- No more than one indentation level.
- Metrics appear as separate lines.
- Findings include useful evidence and location.
- Long paths and descriptions remain intact.
- The output can be scanned quickly in a narrow terminal.
- Markdown and terminal output communicate the same essential information.

## Enforcement

- Add regression tests for every report renderer.
- Test empty, malformed, and long-value inputs.
- Test that output contains no table rows or nested list indentation.
- Run the focused report tests and the full test suite before merging changes to report rendering.
