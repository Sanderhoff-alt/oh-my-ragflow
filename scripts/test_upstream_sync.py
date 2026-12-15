"""Unit and behavioral tests for scripts/sync_latest_stable.py and scripts/sync-latest-stable.sh."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
SYNC_SCRIPT = SCRIPTS_DIR / "sync-latest-stable.sh"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import sync_latest_stable as sync_mod  # noqa: E402

ENV_GIT = {
    "GIT_AUTHOR_NAME": "Test Bot",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test Bot",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


def run_cmd(
    args: list[str], cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"}
    }
    env.update(ENV_GIT)
    return subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True, check=check)


class ParseStableTagsTests(unittest.TestCase):
    def test_filters_prereleases_and_sorts_semver_numerically(self) -> None:
        raw = "\n".join(
            [
                "1111111111111111111111111111111111111111\trefs/tags/v1.2.0",
                "2222222222222222222222222222222222222222\trefs/tags/v1.10.0",
                "3333333333333333333333333333333333333333\trefs/tags/v1.11.0-rc1",
                "4444444444444444444444444444444444444444\trefs/tags/v2.0.0-alpha.1",
                "5555555555555555555555555555555555555555\trefs/tags/v2.0.0-beta",
                "6666666666666666666666666666666666666666\trefs/tags/v2.0.0-dev",
                "7777777777777777777777777777777777777777\trefs/tags/pkg/v9.9.9",
                "8888888888888888888888888888888888888888\trefs/tags/v0.23.1",
            ]
        )
        parsed = sync_mod.parse_stable_tags(raw)
        self.assertEqual(
            parsed,
            [
                ((1, 10, 0), "v1.10.0", "2222222222222222222222222222222222222222"),
                ((1, 2, 0), "v1.2.0", "1111111111111111111111111111111111111111"),
                ((0, 23, 1), "v0.23.1", "8888888888888888888888888888888888888888"),
            ],
        )

    def test_prefers_peeled_commit_sha_over_annotated_tag_sha(self) -> None:
        raw = "\n".join(
            [
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\trefs/tags/v1.2.0",
                "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\trefs/tags/v1.2.0^{}",
                "dddddddddddddddddddddddddddddddddddddddd\trefs/tags/v1.3.0^{}",
                "cccccccccccccccccccccccccccccccccccccccc\trefs/tags/v1.3.0",
            ]
        )
        parsed = sync_mod.parse_stable_tags(raw)
        self.assertEqual(
            parsed,
            [
                ((1, 3, 0), "v1.3.0", "dddddddddddddddddddddddddddddddddddddddd"),
                ((1, 2, 0), "v1.2.0", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"),
            ],
        )

    def test_empty_output_returns_empty_list(self) -> None:
        self.assertEqual(sync_mod.parse_stable_tags(""), [])
        self.assertEqual(sync_mod.parse_stable_tags("deadbeef\trefs/tags/v1.0.0-rc1\n"), [])


class MockedGitSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.upstream = Path(self.tmp.name) / "upstream-ragflow"
        self.upstream.mkdir()
        self.overlay = Path(self.tmp.name) / "overlay"
        self.overlay.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run_main(
        self, argv: list[str], git_handler
    ) -> tuple[int, str, str, list[list[str]]]:
        calls: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs):
            calls.append(cmd)
            git_args = cmd[3:]  # strip ["git", "-C", str(repo)]
            rc, out, err = git_handler(git_args)
            if kwargs.get("check") and rc != 0:
                raise subprocess.CalledProcessError(rc, cmd, output=out, stderr=err)
            return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr=err)

        stdout_buf, stderr_buf = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sync_mod.subprocess, "run", side_effect=fake_run),
            contextlib.redirect_stdout(stdout_buf),
            contextlib.redirect_stderr(stderr_buf),
        ):
            rc = sync_mod.main(argv)
        return rc, stdout_buf.getvalue(), stderr_buf.getvalue(), calls

    def test_check_non_mutating_reports_update_available(self) -> None:
        resolved = str(self.upstream.resolve())
        ls_remote_out = "\n".join(
            [
                "1111111111111111111111111111111111111111\trefs/tags/v1.2.0",
                "2222222222222222222222222222222222222222\trefs/tags/v1.10.0^{}",
                "3333333333333333333333333333333333333333\trefs/tags/v1.11.0-rc1",
            ]
        )

        def handler(args: list[str]):
            if args == ["rev-parse", "--show-toplevel"]:
                return 0, resolved + "\n", ""
            if args == ["rev-parse", "HEAD"]:
                return 0, "1111111111111111111111111111111111111111\n", ""
            if args[:2] == ["ls-remote", "--tags"]:
                return 0, ls_remote_out + "\n", ""
            raise AssertionError(f"unexpected mutating or extra git call: {args}")

        rc, out, err, calls = self._run_main(
            ["--check", "--upstream-dir", str(self.upstream), "--overlay-dir", str(self.overlay)],
            handler,
        )
        self.assertEqual(rc, 0, err)
        self.assertIn("Current        : v1.2.0 (1111111111111111111111111111111111111111)", out)
        self.assertIn("Target stable  : v1.10.0 (2222222222222222222222222222222222222222)", out)
        self.assertIn("Status         : update-available", out)
        for cmd in calls:
            self.assertNotIn("fetch", cmd)
            self.assertNotIn("checkout", cmd)

    def test_tag_override_selects_requested_version(self) -> None:
        resolved = str(self.upstream.resolve())
        ls_remote_out = "\n".join(
            [
                "1111111111111111111111111111111111111111\trefs/tags/v1.2.0",
                "2222222222222222222222222222222222222222\trefs/tags/v1.10.0",
            ]
        )

        def handler(args: list[str]):
            if args == ["rev-parse", "--show-toplevel"]:
                return 0, resolved + "\n", ""
            if args == ["rev-parse", "HEAD"]:
                return 0, "1111111111111111111111111111111111111111\n", ""
            if args[:2] == ["ls-remote", "--tags"]:
                return 0, ls_remote_out + "\n", ""
            raise AssertionError(f"unexpected git call: {args}")

        rc, out, err, _ = self._run_main(
            ["--check", "--tag", "v1.2.0", "--upstream-dir", str(self.upstream)],
            handler,
        )
        self.assertEqual(rc, 0, err)
        self.assertIn("Target stable  : v1.2.0 (1111111111111111111111111111111111111111)", out)
        self.assertIn("Latest stable  : v1.10.0", out)
        self.assertIn("Status         : up-to-date", out)

    def test_rejects_prerelease_tag_argument(self) -> None:
        rc, _, err, calls = self._run_main(
            ["--check", "--tag", "v1.11.0-rc1", "--upstream-dir", str(self.upstream)],
            lambda args: (0, "", ""),
        )
        self.assertEqual(rc, 2)
        self.assertIn("must be an exact stable release tag matching vX.Y.Z", err)
        self.assertEqual(calls, [])

    def test_missing_requested_tag_and_git_errors(self) -> None:
        resolved = str(self.upstream.resolve())

        def missing_handler(args: list[str]):
            if args == ["rev-parse", "--show-toplevel"]:
                return 0, resolved + "\n", ""
            if args == ["rev-parse", "HEAD"]:
                return 0, "1111111111111111111111111111111111111111\n", ""
            if args[:2] == ["ls-remote", "--tags"]:
                return 0, "1111111111111111111111111111111111111111\trefs/tags/v1.2.0\n", ""
            raise AssertionError(f"unexpected git call: {args}")

        rc, _, err, _ = self._run_main(
            ["--check", "--tag", "v9.9.9", "--upstream-dir", str(self.upstream)],
            missing_handler,
        )
        self.assertEqual(rc, 1)
        self.assertIn("requested stable tag 'v9.9.9' not found", err)

        def fail_handler(args: list[str]):
            if args == ["rev-parse", "--show-toplevel"]:
                return 0, resolved + "\n", ""
            if args == ["rev-parse", "HEAD"]:
                return 0, "1111111111111111111111111111111111111111\n", ""
            return 128, "", "fatal: 'badremote' does not appear to be a git repository"

        rc, _, err, _ = self._run_main(
            ["--check", "--remote", "badremote", "--upstream-dir", str(self.upstream)],
            fail_handler,
        )
        self.assertEqual(rc, 1)
        self.assertIn("Error: git command failed", err)
        self.assertNotIn("Traceback", err)

    def test_update_refuses_dirty_worktree(self) -> None:
        resolved = str(self.upstream.resolve())

        def handler(args: list[str]):
            if args == ["rev-parse", "--show-toplevel"]:
                return 0, resolved + "\n", ""
            if args == ["rev-parse", "HEAD"]:
                return 0, "1111111111111111111111111111111111111111\n", ""
            if args[:2] == ["ls-remote", "--tags"]:
                return 0, "2222222222222222222222222222222222222222\trefs/tags/v1.10.0\n", ""
            if args == ["tag", "--points-at", "1111111111111111111111111111111111111111"]:
                return 0, "v1.2.0\n", ""
            if args == ["status", "--porcelain"]:
                return 0, "?? dirty.txt\n", ""
            raise AssertionError(f"unexpected git call after dirty check: {args}")

        rc, _, err, _ = self._run_main(
            ["--update", "--upstream-dir", str(self.upstream)],
            handler,
        )
        self.assertEqual(rc, 1)
        self.assertIn("refusing to update dirty upstream repository", err)

    def test_update_skip_overlay_check_fetches_and_checks_out(self) -> None:
        resolved = str(self.upstream.resolve())
        seen_args: list[list[str]] = []

        def handler(args: list[str]):
            seen_args.append(args)
            if args == ["rev-parse", "--show-toplevel"]:
                return 0, resolved + "\n", ""
            if args == ["rev-parse", "HEAD"]:
                return 0, "1111111111111111111111111111111111111111\n", ""
            if args[:2] == ["ls-remote", "--tags"]:
                return 0, "2222222222222222222222222222222222222222\trefs/tags/v1.10.0\n", ""
            if args[:2] == ["tag", "--points-at"]:
                return 0, "v1.2.0\n", ""
            if args == ["status", "--porcelain"]:
                return 0, "", ""
            if args[:3] == ["fetch", "--tags", "--quiet"]:
                return 0, "", ""
            if args[:3] == ["checkout", "--detach", "--quiet"]:
                return 0, "", ""
            raise AssertionError(f"unexpected git call: {args}")

        rc, out, err, _ = self._run_main(
            [
                "--update",
                "--tag",
                "v1.10.0",
                "--skip-overlay-check",
                "--upstream-dir",
                str(self.upstream),
            ],
            handler,
        )
        self.assertEqual(rc, 0, err)
        self.assertIn("Checking out v1.10.0 (2222222222222222222222222222222222222222)", out)
        self.assertIn(["fetch", "--tags", "--quiet", "origin"], seen_args)
        self.assertIn(
            ["checkout", "--detach", "--quiet", "2222222222222222222222222222222222222222"],
            seen_args,
        )


class OverlayCompatibilityAndCliIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.bare = self.root / "upstream-remote.git"
        self.author_repo = self.root / "author"
        self.submodule_repo = self.root / "upstream-local"
        self.overlay_dir = self.root / "overlay"
        (self.overlay_dir / "trampolines" / "internal" / "router").mkdir(parents=True)
        (
            self.overlay_dir / "trampolines" / "internal" / "router" / "trampoline_ee.go"
        ).write_text(
            "//go:build ee\n\npackage router\n\nfunc SetupEERouter() {}\n",
            encoding="utf-8",
        )

        run_cmd(["git", "init", "--bare", str(self.bare)])
        run_cmd(["git", "clone", str(self.bare), str(self.author_repo)])

        router_stub = self.author_repo / "internal" / "router" / "stub.go"
        router_stub.parent.mkdir(parents=True, exist_ok=True)
        router_stub.write_text(
            "//go:build !ee\n\npackage router\n\nfunc SetupEERouter() {}\n",
            encoding="utf-8",
        )
        self._commit_and_tag("v1.2.0 base", "v1.2.0")

        readme = self.author_repo / "README.md"
        readme.write_text("v1.10.0 docs\n", encoding="utf-8")
        self._commit_and_tag("v1.10.0 compatible", "v1.10.0")

        new_pkg = self.author_repo / "internal" / "newpkg" / "stub.go"
        new_pkg.parent.mkdir(parents=True, exist_ok=True)
        new_pkg.write_text("//go:build !ee\n\npackage newpkg\n", encoding="utf-8")
        self._commit_and_tag("v2.0.0 new !ee package", "v2.0.0")

        run_cmd(["git", "push", "origin", "HEAD:main", "--tags"], cwd=self.author_repo)

        run_cmd(["git", "clone", str(self.bare), str(self.submodule_repo)])
        v120_sha = run_cmd(
            ["git", "rev-parse", "v1.2.0^{commit}"], cwd=self.submodule_repo
        ).stdout.strip()
        run_cmd(["git", "checkout", "--detach", v120_sha], cwd=self.submodule_repo)
        for tag in ("v1.10.0", "v2.0.0"):
            run_cmd(["git", "tag", "-d", tag], cwd=self.submodule_repo)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _commit_and_tag(self, msg: str, tag: str) -> None:
        run_cmd(["git", "add", "."], cwd=self.author_repo)
        run_cmd(["git", "commit", "-m", msg], cwd=self.author_repo)
        run_cmd(["git", "tag", "-a", tag, "-m", f"release {tag}"], cwd=self.author_repo)

    def _sync(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return run_cmd(["bash", str(SYNC_SCRIPT), *args], check=check)

    def test_update_compatible_tag_passes_overlay_check(self) -> None:
        proc = self._sync(
            "--update",
            "--tag",
            "v1.10.0",
            "--upstream-dir",
            str(self.submodule_repo),
            "--overlay-dir",
            str(self.overlay_dir),
        )
        self.assertIn("OVERLAY COMPATIBILITY CHECK: PASSED", proc.stdout)
        self.assertEqual(
            run_cmd(["git", "rev-parse", "HEAD"], cwd=self.submodule_repo).stdout.strip(),
            run_cmd(["git", "rev-parse", "v1.10.0^{commit}"], cwd=self.submodule_repo).stdout.strip(),
        )

    def test_overlay_check_auto_derives_new_not_ee_package_without_mutating_head(self) -> None:
        run_cmd(["git", "fetch", "--tags", "origin"], cwd=self.submodule_repo)
        before_head = run_cmd(["git", "rev-parse", "HEAD"], cwd=self.submodule_repo).stdout.strip()

        proc = self._sync(
            "--overlay-check-ref",
            "v2.0.0",
            "--upstream-dir",
            str(self.submodule_repo),
            "--overlay-dir",
            str(self.overlay_dir),
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("2 packages clean against v2.0.0", proc.stdout)
        self.assertIn("stripped 1 trampoline-overridden symbol(s)", proc.stdout)
        self.assertEqual(
            before_head,
            run_cmd(["git", "rev-parse", "HEAD"], cwd=self.submodule_repo).stdout.strip(),
        )

    def test_overlay_check_rejects_trampoline_without_affirmative_ee_tag(self) -> None:
        (
            self.overlay_dir / "trampolines" / "internal" / "router" / "trampoline_ee.go"
        ).write_text(
            "//go:build !ee\n\npackage router\n\nfunc SetupEERouter() {}\n",
            encoding="utf-8",
        )
        proc = self._sync(
            "--overlay-check-ref",
            "HEAD",
            "--upstream-dir",
            str(self.submodule_repo),
            "--overlay-dir",
            str(self.overlay_dir),
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("trampoline missing affirmative //go:build ee tag", proc.stderr)

    def test_overlay_check_detects_forbidden_baseline_symbol(self) -> None:
        baseline_router = self.overlay_dir / "ee-baseline" / "internal" / "router"
        baseline_router.mkdir(parents=True, exist_ok=True)
        (baseline_router / "stub_ee.go").write_text(
            "//go:build ee\n\npackage router\n\nfunc SetupEERouter() {}\n",
            encoding="utf-8",
        )
        proc = self._sync(
            "--overlay-check-ref",
            "HEAD",
            "--upstream-dir",
            str(self.submodule_repo),
            "--overlay-dir",
            str(self.overlay_dir),
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("trampoline-reserved router symbols", proc.stderr)


if __name__ == "__main__":
    unittest.main()
