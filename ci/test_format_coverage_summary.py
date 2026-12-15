"""Unit tests for ci/format-coverage-summary.py."""

from __future__ import annotations

import importlib.util
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

_MODULE_PATH = Path(__file__).with_name("format-coverage-summary.py")
_SPEC = importlib.util.spec_from_file_location(
    "format_coverage_summary", _MODULE_PATH
)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)


SAMPLE_COVER_FUNC = """\
github.com/infiniflow/ragflow/extensions/model-platform/internal/service/catalog.go:42:\tListModels\t\t100.0%
github.com/infiniflow/ragflow/extensions/model-platform/internal/service/catalog.go:75:\tGetModel\t\t80.0%
github.com/infiniflow/ragflow/extensions/model-platform/internal/handler/routes.go:19:\tRegisterRoutes\t\t0.0%
github.com/infiniflow/ragflow/extensions/model-platform/internal/handler/routes.go:40:\tHealth\t\t\t50.0%
total:\t\t\t\t\t\t\t\t\t\t\t(statements)\t\t72.4%
"""


class TestFormatCoverageSummary(unittest.TestCase):
    def test_parse_and_render_multi_package_table(self) -> None:
        report = _MOD.parse_cover_func(
            SAMPLE_COVER_FUNC,
            strip_prefix="github.com/infiniflow/ragflow/",
        )

        self.assertEqual(len(report.packages), 2)
        self.assertAlmostEqual(report.statement_total_pct, 72.4)
        self.assertEqual(report.total_funcs, 4)
        self.assertEqual(report.total_covered_funcs, 3)

        table = _MOD.render_markdown_table(report)
        expected = "\n".join(
            [
                "| Package | Functions | Covered Funcs | Coverage |",
                "| --- | ---: | ---: | ---: |",
                "| `extensions/model-platform/internal/handler` | 2 | 1/2 | 25.0% |",
                "| `extensions/model-platform/internal/service` | 2 | 2/2 | 90.0% |",
                "| **Total (statements)** | 4 | 3/4 | **72.4%** |",
            ]
        )
        self.assertEqual(table, expected)

    def test_strip_prefix_leaves_non_matching_and_handles_root_file(self) -> None:
        raw = (
            "main.go:10:\tmain\t100.0%\n"
            "other.org/pkg/util.go:5:\tHelper\t50.0%\n"
            "total:\t(statements)\t75.0%\n"
        )
        report = _MOD.parse_cover_func(
            raw, strip_prefix="github.com/infiniflow/ragflow/"
        )
        self.assertIn(".", report.packages)
        self.assertIn("other.org/pkg", report.packages)
        self.assertEqual(report.packages["."].avg_pct, 100.0)
        self.assertEqual(report.packages["other.org/pkg"].avg_pct, 50.0)

    def test_missing_total_line_falls_back_to_average(self) -> None:
        raw = (
            "pkg/a/file.go:1:\tOne\t100.0%\n"
            "pkg/a/file.go:5:\tTwo\t50.0%\n"
        )
        report = _MOD.parse_cover_func(raw)
        self.assertIsNone(report.statement_total_pct)
        self.assertAlmostEqual(report.effective_total_pct, 75.0)
        table = _MOD.render_markdown_table(report)
        self.assertIn("| **Total (avg)** | 2 | 2/2 | **75.0%** |", table)

    def test_empty_input_renders_zero_total(self) -> None:
        report = _MOD.parse_cover_func("\n   \nignored log line\n")
        self.assertEqual(report.packages, {})
        self.assertEqual(report.total_funcs, 0)
        self.assertEqual(report.effective_total_pct, 0.0)
        table = _MOD.render_markdown_table(report, title="### Coverage")
        self.assertTrue(table.startswith("### Coverage\n\n| Package |"))
        self.assertIn("| **Total (avg)** | 0 | 0/0 | **0.0%** |", table)

    def test_cli_reads_file_and_passes_min_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cover_file = Path(tmpdir) / "cover.txt"
            cover_file.write_text(SAMPLE_COVER_FUNC, encoding="utf-8")

            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = _MOD.main(
                    [
                        "--input",
                        str(cover_file),
                        "--strip-prefix",
                        "github.com/infiniflow/ragflow/",
                        "--min-coverage",
                        "70.0",
                    ]
                )

            self.assertEqual(code, 0)
            self.assertEqual(stderr.getvalue(), "")
            self.assertIn("**72.4%**", stdout.getvalue())

    def test_cli_reads_stdin_and_fails_below_min_coverage(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch.object(_MOD.sys, "stdin", io.StringIO(SAMPLE_COVER_FUNC)),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            code = _MOD.main(["--min-coverage", "80.0"])

        self.assertEqual(code, 1)
        self.assertIn("**72.4%**", stdout.getvalue())
        self.assertIn("72.4%", stderr.getvalue())
        self.assertIn("80.0%", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
