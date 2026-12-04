"""
RepoForge Engine Display – Professional Dashboard
"""

import time
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, BarColumn, TextColumn, TimeElapsedColumn
from rich.layout import Layout
from rich.live import Live

console = Console()


class Display:

    @staticmethod
    def header():
        console.print(
            Panel(
                "🔥 RepoForge Engine\n"
                "Autonomous AI Software Engineering Platform",
                expand=False,
                style="bold cyan"
            )
        )

    @staticmethod
    def progress_bars(stages: dict):
        """Show animated progress bars for pipeline stages."""
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console,
            transient=True,
        ) as progress:
            tasks = {}
            for stage in ["Scanner", "Intelligence", "V4 Analysis", "Agent Council", "Consensus", "Execution", "Validation", "Git", "Report"]:
                tasks[stage] = progress.add_task(f"[cyan]{stage}...", total=100)

            # Simulate progress (in real usage, update from actual stages)
            for i in range(1, 101, 5):
                for task in tasks.values():
                    progress.update(task, advance=5)
                time.sleep(0.02)

    @staticmethod
    def multi_repo_table(projects: list):
        """Render a table of multiple repositories with health scores."""
        table = Table(title="📊 Multi‑Repo Dashboard")
        table.add_column("Repository", style="cyan")
        table.add_column("Health", justify="center")
        table.add_column("Issues", justify="center")
        table.add_column("Last Action", style="green")

        for p in projects:
            table.add_row(
                p.get("name", "unknown"),
                f"{p.get('score', 0)}/100 {p.get('grade', 'N/A')}",
                str(p.get('issues', 0)),
                p.get('last_action', 'none')
            )
        console.print(table)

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
        """Build a flat report using only signals present in the scan result."""
        quality = quality if isinstance(quality, dict) else {}
        scan = scan if isinstance(scan, dict) else {}
        breakdown = quality.get("breakdown", {})
        breakdown = breakdown if isinstance(breakdown, dict) else {}
        signals = quality.get("signals", {})
        signals = signals if isinstance(signals, dict) else {}

        try:
            score = max(0, min(100, int(quality.get("score", 0))))
        except (TypeError, ValueError):
            score = 0
        grade = quality.get("grade") or Display._metric_grade(score)

        lines = [f"Quality Score: {score}/100 (Grade {grade})"]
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
            ("testing", "Testing Score", testing_note),
            ("security", "Security Score", security_note),
            ("maintainability", "Maintainability", "Repository structure and maintenance signals evaluated."),
        )
        for key, label, note in metrics:
            if key not in breakdown:
                continue
            try:
                value = max(0, min(100, int(breakdown[key])))
            except (TypeError, ValueError):
                continue
            metric_grade = Display._metric_grade(value)
            lines.append(f"  {label}: {value}/100 (Grade {metric_grade}) — {note}")

        threats = scan.get("threats", scan.get("issues", []))
        if not isinstance(threats, list):
            threats = []
        critical = [
            item for item in threats
            if isinstance(item, dict) and str(item.get("severity", "")).upper() == "CRITICAL"
        ]
        warnings = [
            item for item in threats
            if isinstance(item, dict) and str(item.get("severity", "")).upper() != "CRITICAL"
        ]

        lines.append("")
        lines.append("Issues Found:")
        if critical:
            lines.append(f"  ✗ {len(critical)} critical finding(s)")
            for item in critical[:3]:
                location = item.get("file") or "unknown file"
                description = item.get("description") or item.get("message") or "Review this finding."
                lines.append(f"  {location} — {description}")
        else:
            lines.append("  ✓ No critical findings reported by the scanner.")

        if warnings:
            lines.append(f"  ⚠ {len(warnings)} warning(s)")
            for item in warnings[:3]:
                location = item.get("file") or "unknown file"
                description = item.get("description") or item.get("message") or "Review this finding."
                lines.append(f"  {location} — {description}")
        else:
            lines.append("  ✓ No additional scanner warnings reported.")

        if critical:
            verdict = "Fix the critical security findings first, then rerun the scan before release."
        elif score < 60:
            verdict = "Address the weakest quality signals before treating this repository as release-ready."
        elif warnings:
            verdict = "Review the warnings, run the repository's tests, and rescan before release."
        else:
            verdict = "No scanner findings were reported; run the test suite and review the changes before release."
        lines.extend(["", f"Verdict: {verdict}"])
        return lines

    @staticmethod
    def quality_report(quality, scan):
        """Print the flat quality report without changing scoring or scan data."""
        for line in Display._quality_report_lines(quality, scan):
            console.print(line, markup=False)

    @staticmethod
    def forge_result(result, show_progress=True):
        """Main display for a single repo run."""
        Display.header()

        # Optional progress bar
        if show_progress:
            stages = result.get("stages", {})
            Display.progress_bars(stages)

        console.print("\n🎯 Task")
        console.print(result.get("prompt", ""))

        stages = result.get("stages", {})

        # Repository Analysis
        scan = stages.get("scan", {})
        table = Table(title="🔍 Repository Analysis")
        table.add_column("Metric")
        table.add_column("Value")
        stats = scan.get("statistics", {})
        table.add_row("Files", str(stats.get("files", 0)))
        table.add_row("Lines", str(stats.get("lines", 0)))
        languages = scan.get("languages", {})
        if isinstance(languages, dict):
            language_text = ", ".join(languages.keys())
        else:
            language_text = str(languages)
        table.add_row("Languages", language_text)
        console.print(table)

        # Intelligence — flat, human-readable quality report
        intelligence = stages.get("intelligence", {})
        quality = intelligence.get("quality_score", {})
        console.print("\n🧠 RepoForge Quality Report")
        Display.quality_report(quality, scan)

        # V4 Improvement Intelligence
        v4 = stages.get("v4_analysis", {})
        if v4:
            console.print("\n🧠 V4 Improvement Intelligence")
            raw_issues = v4.get("raw_issues", [])
            ranked = v4.get("ranked_issues", [])
            selected = v4.get("selected_improvement")
            console.print(f"   Issues Detected: {len(raw_issues)}")
            if ranked:
                console.print("   Top Improvements:")
                for i, issue in enumerate(ranked[:3], 1):
                    console.print(f"     {i}. {issue.get('type')} (score: {issue.get('value_score', 0):.3f})")
            if selected:
                console.print(f"   ✅ Selected: {selected.get('type')}")
            else:
                console.print("   ℹ️  No improvement selected")

        # V5 Agent Intelligence
        v5 = stages.get("v5_agents", {})
        if v5 and v5.get("enabled", False):
            console.print("\n🧠 Agent Council")
            coordinated = v5.get("coordinated", {})
            if coordinated:
                agents = coordinated.get("agents_run", [])
                if agents:
                    console.print(f"   Agents: {', '.join(agents)}")
                suggestions_count = len(coordinated.get("findings", []))
                console.print(f"   Suggestions: {suggestions_count}")

            consensus = v5.get("consensus", {})
            selected_actions = consensus.get("selected_actions", [])
            if selected_actions:
                console.print("\n   🎯 Selected Action:")
                top = selected_actions[0]
                console.print(f"      {top['action']}")
                console.print(f"      Priority: {top['priority']}/3")
                console.print(f"      Score: {top['score']:.2f}")
                console.print(f"      Agent: {', '.join(top['agent'])}")
            else:
                console.print("   ℹ️  No action selected by consensus.")

        # Recommendations
        recommendations = intelligence.get("recommendations", [])
        if recommendations:
            console.print("\n💡 Recommendations")
            for item in recommendations[:5]:
                if isinstance(item, dict):
                    console.print(f"- {item.get('title', '')}")
                else:
                    console.print(f"- {item}")

        # Forge Actions
        forge = stages.get("forge", {})
        console.print("\n🔨 Forge Actions")
        forge_table = Table()
        forge_table.add_column("Metric")
        forge_table.add_column("Value")
        if isinstance(forge, dict):
            total = forge.get("total_actions", forge.get("detected", 0))
            completed = forge.get("completed", 0)
        else:
            total = 0
            completed = 0
        forge_table.add_row("Detected", str(total))
        forge_table.add_row("Completed", str(completed))
        console.print(forge_table)

        # Validation
        validation = stages.get("validation", {})
        syntax = validation.get("syntax", {})
        console.print("\n🛡 Safety")
        console.print(f"Validation: {'✅' if syntax.get('passed', False) else '❌'}")

        # Git
        git = stages.get("git", {})
        console.print("\n📦 Git")
        if isinstance(git, dict):
            console.print(git.get("message", "Checkpoint complete"))
        else:
            console.print("Checkpoint complete")

        console.print("\n🚀 RepoForge Engine finished")