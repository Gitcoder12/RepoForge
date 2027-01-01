"""
RepoForge Engine Display — flat, readable terminal output.
"""

import time

from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

console = Console()


class Display:
    @staticmethod
    def header():
        console.print("RepoForge Engine")
        console.print("Autonomous AI Software Engineering Platform")

    @staticmethod
    def progress_bars(stages: dict):
        """Show pipeline progress without adding nested report layouts."""
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console,
            transient=True,
        ) as progress:
            tasks = {}
            for stage in [
                "Scanner",
                "Intelligence",
                "V4 Analysis",
                "Agent Council",
                "Consensus",
                "Execution",
                "Validation",
                "Git",
                "Report",
            ]:
                tasks[stage] = progress.add_task(f"{stage}...", total=100)

            # Simulate progress (in real usage, update from actual stages).
            for _ in range(1, 101, 5):
                for task in tasks.values():
                    progress.update(task, advance=5)
                time.sleep(0.02)

    @staticmethod
    def multi_repo_table(projects: list):
        """Keep the public method name while rendering a flat repository list."""
        console.print("Multi-Repository Dashboard")
        if not projects:
            console.print("- No repositories to display.")
            return

        for project in projects:
            name = project.get("name", "unknown")
            score = project.get("score", 0)
            grade = project.get("grade", "N/A")
            issues = project.get("issues", 0)
            last_action = project.get("last_action", "none")
            console.print(
                f"- {name}: Health {score}/100 (Grade {grade}); "
                f"Issues: {issues}; Last action: {last_action}"
            )

    @staticmethod
    def _metric_grade(value):
        """Use the same score bands as the quality score engine."""
        try:
            score = max(0, min(100, int(value)))
        except (TypeError, ValueError):
            score = 0
        if score >= 90:
            return "A"
        if score >= 75:
            return "B"
        if score >= 60:
            return "C"
        if score >= 40:
            return "D"
        return "F"

    @staticmethod
    def _quality_report_lines(quality, scan):
        """Build a flat, Markdown-friendly report from available scan evidence."""
        scan = scan if isinstance(scan, dict) else {}

        if isinstance(quality, dict):
            quality_data = quality
            raw_score = quality_data.get("score", 0)
        else:
            # Preserve the legacy API where quality_score may be a scalar.
            quality_data = {}
            raw_score = quality if quality is not None else 0

        try:
            score = max(0, min(100, int(raw_score)))
        except (TypeError, ValueError):
            score = 0

        grade = quality_data.get("grade") or Display._metric_grade(score)
        breakdown = quality_data.get("breakdown", {})
        breakdown = breakdown if isinstance(breakdown, dict) else {}
        signals = quality_data.get("signals", {})
        signals = signals if isinstance(signals, dict) else {}

        lines = [
            f"Quality Score: {score}/100 (Grade {grade})",
            "",
            "Quality Metrics:",
        ]

        documentation_signals = []
        if signals.get("has_readme"):
            documentation_signals.append("README detected")
        if signals.get("has_docs"):
            documentation_signals.append("docs directory detected")
        if signals.get("has_license"):
            documentation_signals.append("LICENSE detected")
        documentation_note = (
            "; ".join(documentation_signals)
            if documentation_signals
            else "No README, docs directory, or LICENSE signal detected."
        )
        testing_note = (
            "Test files or a test directory detected; execution coverage was not measured."
            if signals.get("has_tests")
            else "No test files or test directory detected."
        )
        security_note = (
            "Heuristic score; CI configuration detected."
            if signals.get("has_ci")
            else "Heuristic score; no CI configuration signal detected."
        )
        metrics = (
            ("documentation", "Documentation", documentation_note),
            ("testing", "Testing", testing_note),
            ("security", "Security", security_note),
            (
                "maintainability",
                "Maintainability",
                "Repository structure and maintenance signals evaluated.",
            ),
        )

        metric_count = 0
        for key, label, note in metrics:
            if key not in breakdown:
                continue
            try:
                value = max(0, min(100, int(breakdown[key])))
            except (TypeError, ValueError):
                continue
            metric_grade = Display._metric_grade(value)
            lines.append(f"- {label}: {value}/100 (Grade {metric_grade}) — {note}")
            metric_count += 1
        if metric_count == 0:
            lines.append("- No quality breakdown metrics were provided.")

        threats = scan.get("threats", scan.get("issues", []))
        if not isinstance(threats, list):
            threats = []
        valid_threats = [item for item in threats if isinstance(item, dict)]
        critical = [
            item for item in valid_threats if str(item.get("severity", "")).upper() == "CRITICAL"
        ]
        warnings = [
            item for item in valid_threats if str(item.get("severity", "")).upper() != "CRITICAL"
        ]

        lines.extend(["", "Issues Found:"])
        if critical:
            lines.append(f"- ✗ Critical findings: {len(critical)}")
            for item in critical[:3]:
                location = item.get("file") or "unknown file"
                description = (
                    item.get("description") or item.get("message") or "Review this finding."
                )
                lines.append(f"- {location} — {description}")
            if len(critical) > 3:
                lines.append(f"- Additional critical findings not shown: {len(critical) - 3}")
        else:
            lines.append("- ✓ No critical findings reported by the scanner.")

        if warnings:
            lines.append(f"- ⚠ Warnings: {len(warnings)}")
            for item in warnings[:3]:
                location = item.get("file") or "unknown file"
                description = (
                    item.get("description") or item.get("message") or "Review this finding."
                )
                lines.append(f"- {location} — {description}")
            if len(warnings) > 3:
                lines.append(f"- Additional warnings not shown: {len(warnings) - 3}")
        else:
            lines.append("- ✓ No additional scanner warnings reported.")

        if critical:
            verdict = (
                "Fix the critical security findings first, then rerun the scan before release."
            )
        elif score < 60:
            verdict = (
                "Address the weakest quality signals before treating this repository "
                "as release-ready."
            )
        elif warnings:
            verdict = "Review the warnings, run the repository's tests, and rescan before release."
        else:
            verdict = (
                "No scanner findings were reported; run the test suite and review "
                "the changes before release."
            )
        lines.extend(["", f"Verdict: {verdict}"])
        return lines

    @staticmethod
    def quality_report(quality, scan):
        """Print the flat quality report without changing scoring or scan data."""
        for line in Display._quality_report_lines(quality, scan):
            console.print(line, markup=False)

    @staticmethod
    def forge_result(result, show_progress=True):
        """Main display for a single repository run."""
        result = result if isinstance(result, dict) else {}
        Display.header()

        stages = result.get("stages", {})
        stages = stages if isinstance(stages, dict) else {}

        if show_progress:
            Display.progress_bars(stages)

        console.print("")
        console.print("Task")
        console.print(str(result.get("prompt", "")))

        scan = stages.get("scan", {})
        scan = scan if isinstance(scan, dict) else {}
        stats = scan.get("statistics", {})
        stats = stats if isinstance(stats, dict) else {}
        languages = scan.get("languages", {})
        if isinstance(languages, dict):
            language_text = ", ".join(languages.keys()) or "Not detected"
        else:
            language_text = str(languages) if languages else "Not detected"

        console.print("")
        console.print("Repository Analysis")
        console.print(f"- Files: {stats.get('files', 0)}")
        console.print(f"- Lines: {stats.get('lines', 0)}")
        console.print(f"- Languages: {language_text}")

        intelligence = stages.get("intelligence", {})
        intelligence = intelligence if isinstance(intelligence, dict) else {}
        quality = intelligence.get("quality_score", {})
        console.print("")
        console.print("RepoForge Quality Report")
        Display.quality_report(quality, scan)

        v4 = stages.get("v4_analysis", {})
        if isinstance(v4, dict) and v4:
            raw_issues = v4.get("raw_issues", [])
            raw_issues = raw_issues if isinstance(raw_issues, list) else []
            ranked = v4.get("ranked_issues", [])
            ranked = ranked if isinstance(ranked, list) else []
            selected = v4.get("selected_improvement")

            console.print("")
            console.print("Improvement Intelligence")
            console.print(f"- Issues detected: {len(raw_issues)}")
            for issue in ranked[:3]:
                if isinstance(issue, dict):
                    console.print(
                        f"- Suggested improvement: {issue.get('type', 'Unknown')} "
                        f"(score: {issue.get('value_score', 0):.3f})"
                    )
            if selected:
                console.print(f"- Selected improvement: {selected.get('type', 'Unknown')}")
            else:
                console.print("- No improvement selected.")

        v5 = stages.get("v5_agents", {})
        if isinstance(v5, dict) and v5.get("enabled", False):
            coordinated = v5.get("coordinated", {})
            coordinated = coordinated if isinstance(coordinated, dict) else {}
            agents = coordinated.get("agents_run", [])
            agents = agents if isinstance(agents, list) else []
            findings = coordinated.get("findings", [])
            findings = findings if isinstance(findings, list) else []

            console.print("")
            console.print("Agent Council")
            if agents:
                console.print(f"- Agents: {', '.join(map(str, agents))}")
            console.print(f"- Suggestions: {len(findings)}")

            consensus = v5.get("consensus", {})
            consensus = consensus if isinstance(consensus, dict) else {}
            selected_actions = consensus.get("selected_actions", [])
            selected_actions = selected_actions if isinstance(selected_actions, list) else []
            if selected_actions and isinstance(selected_actions[0], dict):
                top = selected_actions[0]
                console.print(f"- Selected action: {top.get('action', 'Unknown')}")
                console.print(f"- Priority: {top.get('priority', 'N/A')}/3")
                console.print(f"- Score: {top.get('score', 0)}")
                agents_for_action = top.get("agent", [])
                if isinstance(agents_for_action, list):
                    console.print(f"- Agents: {', '.join(map(str, agents_for_action))}")
                elif agents_for_action:
                    console.print(f"- Agent: {agents_for_action}")
            else:
                console.print("- No action selected by consensus.")

        recommendations = intelligence.get("recommendations", [])
        if isinstance(recommendations, list) and recommendations:
            console.print("")
            console.print("Recommendations")
            for item in recommendations[:5]:
                if isinstance(item, dict):
                    console.print(f"- {item.get('title', 'Untitled recommendation')}")
                else:
                    console.print(f"- {item}")

        forge = stages.get("forge", {})
        forge = forge if isinstance(forge, dict) else {}
        total = forge.get("total_actions", forge.get("detected", 0))
        completed = forge.get("completed", 0)
        console.print("")
        console.print("Forge Actions")
        console.print(f"- Detected: {total}")
        console.print(f"- Completed: {completed}")

        validation = stages.get("validation", {})
        validation = validation if isinstance(validation, dict) else {}
        syntax = validation.get("syntax", {})
        syntax = syntax if isinstance(syntax, dict) else {}
        console.print("")
        console.print("Safety")
        console.print(f"- Validation: {'✓ PASS' if syntax.get('passed', False) else '✗ FAIL'}")

        git = stages.get("git", {})
        console.print("")
        console.print("Git")
        if isinstance(git, dict):
            console.print(f"- {git.get('message', 'Checkpoint complete')}")
        else:
            console.print("- Checkpoint complete")

        console.print("")
        console.print("RepoForge Engine finished")
