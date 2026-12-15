#!/usr/bin/env python3
"""Render a Markdown coverage summary table from `go tool cover -func` output."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

_FUNC_LINE_RE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):\s+(?P<func>\S+)\s+(?P<pct>\d+(?:\.\d+)?)%$"
)
_TOTAL_LINE_RE = re.compile(
    r"^total:\s+\(statements\)\s+(?P<pct>\d+(?:\.\d+)?)%$"
)


@dataclass
class PackageStats:
    """Aggregated function-level coverage statistics for a Go package."""

    func_count: int = 0
    covered_funcs: int = 0
    pct_sum: float = 0.0

    def add(self, pct: float) -> None:
        self.func_count += 1
        if pct > 0.0:
            self.covered_funcs += 1
        self.pct_sum += pct

    @property
    def avg_pct(self) -> float:
        return self.pct_sum / self.func_count if self.func_count else 0.0


@dataclass
class CoverageReport:
    """Parsed `go tool cover -func` summary across packages."""

    packages: dict[str, PackageStats] = field(default_factory=dict)
    statement_total_pct: float | None = None

    @property
    def total_funcs(self) -> int:
        return sum(pkg.func_count for pkg in self.packages.values())

    @property
    def total_covered_funcs(self) -> int:
        return sum(pkg.covered_funcs for pkg in self.packages.values())

    @property
    def effective_total_pct(self) -> float:
        if self.statement_total_pct is not None:
            return self.statement_total_pct
        total_funcs = self.total_funcs
        if total_funcs == 0:
            return 0.0
        return sum(pkg.pct_sum for pkg in self.packages.values()) / total_funcs


def _extract_package(file_path: str, strip_prefix: str) -> str:
    pkg = file_path.rsplit("/", 1)[0] if "/" in file_path else "."
    if strip_prefix and pkg.startswith(strip_prefix):
        pkg = pkg[len(strip_prefix) :].lstrip("/") or "."
    return pkg


def parse_cover_func(text: str, strip_prefix: str = "") -> CoverageReport:
    """Parse `go tool cover -func` output into per-package and total stats."""
    report = CoverageReport()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        total_match = _TOTAL_LINE_RE.match(line)
        if total_match:
            report.statement_total_pct = float(total_match.group("pct"))
            continue

        func_match = _FUNC_LINE_RE.match(line)
        if func_match:
            pkg = _extract_package(func_match.group("file"), strip_prefix)
            stats = report.packages.setdefault(pkg, PackageStats())
            stats.add(float(func_match.group("pct")))

    return report


def render_markdown_table(
    report: CoverageReport, title: str | None = None
) -> str:
    """Render a CoverageReport as a GitHub-flavored Markdown table."""
    lines: list[str] = []
    if title:
        lines.append(title)
        lines.append("")

    lines.extend(
        [
            "| Package | Functions | Covered Funcs | Coverage |",
            "| --- | ---: | ---: | ---: |",
        ]
    )

    for pkg in sorted(report.packages):
        stats = report.packages[pkg]
        lines.append(
            f"| `{pkg}` | {stats.func_count} "
            f"| {stats.covered_funcs}/{stats.func_count} "
            f"| {stats.avg_pct:.1f}% |"
        )

    total_label = (
        "**Total (statements)**"
        if report.statement_total_pct is not None
        else "**Total (avg)**"
    )
    lines.append(
        f"| {total_label} | {report.total_funcs} "
        f"| {report.total_covered_funcs}/{report.total_funcs} "
        f"| **{report.effective_total_pct:.1f}%** |"
    )
    return "\n".join(lines)


def _read_input(input_path: str | None) -> str:
    if input_path is None or input_path == "-":
        return sys.stdin.read()
    return Path(input_path).read_text(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        "-i",
        default="-",
        help="Path to `go tool cover -func` output file, or '-' for stdin.",
    )
    parser.add_argument(
        "--strip-prefix",
        default="",
        help="Optional module prefix to strip from package paths.",
    )
    parser.add_argument(
        "--title",
        default=None,
        help="Optional Markdown heading rendered above the table.",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=None,
        help="Optional minimum total coverage percentage threshold.",
    )

    args = parser.parse_args(argv)
    text = _read_input(args.input)
    report = parse_cover_func(text, strip_prefix=args.strip_prefix)
    print(render_markdown_table(report, title=args.title))

    if (
        args.min_coverage is not None
        and report.effective_total_pct < args.min_coverage
    ):
        print(
            f"Coverage {report.effective_total_pct:.1f}% is below minimum "
            f"threshold {args.min_coverage:.1f}%",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
