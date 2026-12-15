#!/usr/bin/env python3
"""Sync upstream/ragflow across stable vX.Y.Z releases and verify overlay compatibility."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

STABLE_TAG_INPUT_RE = re.compile(r"^v\d+\.\d+\.\d+$")
STABLE_REF_RE = re.compile(r"^refs/tags/(v(\d+)\.(\d+)\.(\d+))(\^\{\})?$")
FORBIDDEN_BASELINE_SYMBOL_RE = re.compile(r"\bfunc\s+(?:SetupEERouter|RegisterEE)")
DERIVED_SUMMARY_RE = re.compile(r"across\s+(\d+)\s+package\(s\)")
EXCLUDED_DIRS = frozenset({".git", "vendor", "node_modules", "extensions", "web"})
GIT_ENV_STRIP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY")
GENERATOR_DIR = (
    Path(__file__).resolve().parent.parent
    / "extensions"
    / "model-platform"
    / "scripts"
    / "gen_ee_baseline"
)


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in GIT_ENV_STRIP}


def _git(
    repo: Path, args: list[str], *, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        env=_clean_env(),
        text=True,
        capture_output=True,
        check=check,
    )


def verify_upstream_repo(upstream_dir: Path) -> Path:
    """Resolve upstream_dir and confirm it is a repository root (not a parent dir)."""
    if upstream_dir.is_dir():
        resolved = upstream_dir.resolve()
        top = _git(resolved, ["rev-parse", "--show-toplevel"], check=False)
        if top.returncode == 0 and Path(top.stdout.strip()).resolve() == resolved:
            return resolved
    raise RuntimeError(f"upstream git repository not found at {upstream_dir}")


def parse_stable_tags(raw_lines: str) -> list[tuple[tuple[int, int, int], str, str]]:
    """Parse git tag output, keep exact vX.Y.Z refs, peel ^{}, and sort descending."""
    entries: dict[str, tuple[tuple[int, int, int], str, bool]] = {}
    for raw in raw_lines.splitlines():
        parts = raw.strip().split()
        if len(parts) >= 2 and (m := STABLE_REF_RE.match(parts[1])):
            tag = m.group(1)
            ver = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
            peeled = bool(m.group(5))
            prev = entries.get(tag)
            if prev is None or peeled or not prev[2]:
                entries[tag] = (ver, parts[0], peeled)
    return sorted(
        ((ver, name, sha) for name, (ver, sha, _) in entries.items()),
        key=lambda item: item[0],
        reverse=True,
    )


def resolve_local_tag(upstream_dir: Path, commit: str) -> str:
    """Return the highest stable vX.Y.Z tag pointing at commit, or <untagged>."""
    res = _git(upstream_dir, ["tag", "--points-at", commit], check=False)
    if res.returncode != 0:
        return "<untagged>"
    matches = sorted(
        (
            (tuple(int(p) for p in tag[1:].split(".")), tag)
            for line in res.stdout.splitlines()
            if STABLE_TAG_INPUT_RE.match(tag := line.strip())
        ),
        reverse=True,
    )
    return matches[0][1] if matches else "<untagged>"


def _discover_upstream_build_tagged_go_files(upstream_dir: Path, commit: str) -> list[str]:
    """Return sorted Go file paths at commit containing a build tag header."""
    res = _git(
        upstream_dir,
        ["grep", "-l", "-E", r"^//(go:build|[[:space:]]*\+build)", commit, "--", "*.go"],
        check=False,
    )
    if res.returncode not in (0, 1):
        raise subprocess.CalledProcessError(
            res.returncode, res.args, output=res.stdout, stderr=res.stderr
        )
    paths: set[str] = set()
    for line in res.stdout.splitlines():
        _, _, rel_path = line.partition(":")
        if not rel_path:
            continue
        rel = PurePosixPath(rel_path)
        if any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
            continue
        paths.add(rel_path)
    return sorted(paths)


def _has_forbidden_baseline_symbols(baseline_dir: Path) -> list[Path]:
    """Return stale static ee-baseline Go files declaring trampoline-reserved symbols."""
    if not baseline_dir.is_dir():
        return []
    offenders: list[Path] = []
    for go_file in sorted(baseline_dir.rglob("*.go")):
        content = go_file.read_text(encoding="utf-8", errors="ignore")
        if FORBIDDEN_BASELINE_SYMBOL_RE.search(content):
            offenders.append(go_file)
    return offenders


def _run_ee_baseline_check(
    upstream_dir: Path, commit: str, trampolines_dir: Path | None
) -> subprocess.CompletedProcess[str]:
    """Run gen_ee_baseline --check-only against a git commit without mutating HEAD."""
    with tempfile.TemporaryDirectory(prefix="omh-ee-check-") as tmp:
        stage_dir = Path(tmp)
        for rel_path in _discover_upstream_build_tagged_go_files(upstream_dir, commit):
            dst = stage_dir / rel_path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(_git(upstream_dir, ["show", f"{commit}:{rel_path}"]).stdout, encoding="utf-8")
        cmd = ["go", "run", ".", "--check-only", "--upstream", str(stage_dir)]
        if trampolines_dir is not None:
            cmd.extend(["--trampolines-dir", str(trampolines_dir)])
        return subprocess.run(
            cmd,
            cwd=GENERATOR_DIR,
            env=_clean_env(),
            text=True,
            capture_output=True,
            check=False,
        )


def check_overlay_compatibility(
    upstream_dir: Path, overlay_dir: Path, ref: str = "HEAD"
) -> int:
    """Verify auto-derived EE baseline and trampolines against an upstream git ref."""
    if not ref or ref.startswith("-"):
        sys.stderr.write(f"Error: invalid git ref '{ref}'\n")
        return 2
    resolved_res = _git(upstream_dir, ["rev-parse", "--verify", f"{ref}^{{commit}}"], check=False)
    if resolved_res.returncode != 0:
        sys.stderr.write(f"Error: unable to resolve commit for ref '{ref}' in {upstream_dir}\n")
        return 1
    resolved_commit = resolved_res.stdout.strip()

    banner = "=" * 70
    print(f"{banner}\n          oh-my-ragflow EE Overlay Compatibility Check\n{banner}")
    print(
        f"Upstream dir : {upstream_dir}\n"
        f"Target ref   : {ref} ({resolved_commit})\n"
        f"Overlay dir  : {overlay_dir}"
    )
    if not overlay_dir.is_dir():
        sys.stderr.write(f"[FAIL] Overlay directory not found at {overlay_dir}\n")
        return 1

    baseline_dir = overlay_dir / "ee-baseline"
    trampolines_dir = overlay_dir / "trampolines"
    tramp_arg = trampolines_dir if trampolines_dir.is_dir() else None
    gen_res = _run_ee_baseline_check(upstream_dir, resolved_commit, tramp_arg)
    offenders = _has_forbidden_baseline_symbols(baseline_dir)

    failures = 0
    pkg_count = 0
    if gen_res.returncode != 0:
        sys.stderr.write("[FAIL] EE baseline derivation / trampoline validation failed:\n")
        detail = (gen_res.stderr or gen_res.stdout).strip()
        if detail:
            for line in detail.splitlines():
                sys.stderr.write(f"       {line}\n")
        failures += 1
    else:
        summary = gen_res.stdout.strip()
        if summary:
            print(summary)
        if m := DERIVED_SUMMARY_RE.search(summary):
            pkg_count = int(m.group(1))

    if offenders:
        sys.stderr.write("[FAIL] ee-baseline declares trampoline-reserved router symbols:\n")
        for path in offenders:
            sys.stderr.write(f"       - {path}\n")
        failures += 1
    else:
        print("[PASS] Symbol isolation verified: no trampoline symbol collisions.")

    print(banner)
    if failures == 0:
        print(f">>> OVERLAY COMPATIBILITY CHECK: PASSED ({pkg_count} packages clean against {ref}) <<<")
        return 0
    sys.stderr.write(f">>> OVERLAY COMPATIBILITY CHECK: FAILED ({failures} check(s) failed against {ref}) <<<\n")
    return 1


def build_parser(repo_root: Path) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scripts/sync-latest-stable.sh", description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", "-n", "--dry-run", dest="mode", action="store_const", const="check")
    mode.add_argument("--update", "-u", dest="mode", action="store_const", const="update")
    mode.add_argument("--overlay-check-ref", metavar="GIT_REF")
    parser.set_defaults(mode="check")
    for flag in ("--offline", "--check-overlay", "--skip-overlay-check"):
        parser.add_argument(flag, action="store_true")
    parser.add_argument("--tag")
    parser.add_argument("--upstream-dir", type=Path, default=repo_root / "upstream" / "ragflow")
    parser.add_argument(
        "--overlay-dir",
        type=Path,
        default=repo_root / "extensions" / "model-platform" / "overlay",
    )
    parser.add_argument("--remote", default="origin")
    return parser


def _run_check_mode(
    args: argparse.Namespace,
    upstream_dir: Path,
    overlay_dir: Path,
    target_tag: str,
    target_commit: str,
    status: str,
) -> int:
    if args.check_overlay:
        has_local = (
            _git(upstream_dir, ["rev-parse", "--verify", f"{target_commit}^{{commit}}"], check=False).returncode
            == 0
        )
        if not has_local:
            print(
                f"Note: target commit {target_commit} is not fetched locally; "
                "checking overlay compatibility against pinned HEAD."
            )
        rc = check_overlay_compatibility(upstream_dir, overlay_dir, target_commit if has_local else "HEAD")
        if rc != 0:
            return rc
    if status == "update-available":
        print(f"Hint: run scripts/sync-latest-stable.sh --update --tag {target_tag} to update upstream/ragflow.")
    return 0


def _run_update_mode(
    args: argparse.Namespace,
    upstream_dir: Path,
    overlay_dir: Path,
    current_commit: str,
    target_tag: str,
    target_commit: str,
) -> int:
    if _git(upstream_dir, ["status", "--porcelain"]).stdout.strip():
        sys.stderr.write(f"Error: refusing to update dirty upstream repository at {upstream_dir}\n")
        return 1
    if not args.offline:
        print(f"[sync] Fetching tags from {args.remote}...")
        _git(upstream_dir, ["fetch", "--tags", "--quiet", args.remote])
    if current_commit != target_commit:
        print(f"[sync] Checking out {target_tag} ({target_commit})...")
        _git(upstream_dir, ["checkout", "--detach", "--quiet", target_commit])
    else:
        print(f"[sync] Already at target stable commit {target_commit}.")
    if args.skip_overlay_check:
        return 0
    return check_overlay_compatibility(upstream_dir, overlay_dir, target_commit)


def _run_sync(args: argparse.Namespace, upstream_dir: Path, overlay_dir: Path) -> int:
    current_commit = _git(upstream_dir, ["rev-parse", "HEAD"]).stdout.strip()
    tag_cmd = (
        [
            "for-each-ref",
            "--format=%(if)%(*objectname)%(then)%(*objectname)%(else)%(objectname)%(end)\t%(refname)",
            "refs/tags",
        ]
        if args.offline
        else ["ls-remote", "--tags", args.remote, "refs/tags/v*"]
    )
    stable_tags = parse_stable_tags(_git(upstream_dir, tag_cmd).stdout)
    if not stable_tags:
        sys.stderr.write("Error: no stable release tags matching vX.Y.Z were found\n")
        return 1

    tag_map = {name: sha for _, name, sha in stable_tags}
    latest_tag = stable_tags[0][1]
    if args.tag and args.tag not in tag_map:
        sys.stderr.write(f"Error: requested stable tag '{args.tag}' not found\n")
        return 1
    target_tag = args.tag or latest_tag
    target_commit = tag_map[target_tag]
    current_tag = next((name for _, name, sha in stable_tags if sha == current_commit), None)
    if current_tag is None:
        current_tag = resolve_local_tag(upstream_dir, current_commit)
    status = "up-to-date" if current_commit == target_commit else "update-available"
    mode_label = f"{args.mode} (offline)" if args.offline else args.mode

    print(
        f"Upstream dir   : {upstream_dir}\n"
        f"Mode           : {mode_label}\n"
        f"Current        : {current_tag} ({current_commit})\n"
        f"Target stable  : {target_tag} ({target_commit})\n"
        f"Latest stable  : {latest_tag}\n"
        f"Status         : {status}"
    )

    if args.mode == "check":
        return _run_check_mode(args, upstream_dir, overlay_dir, target_tag, target_commit, status)
    return _run_update_mode(args, upstream_dir, overlay_dir, current_commit, target_tag, target_commit)


def main(argv: list[str] | None = None) -> int:
    args = build_parser(Path(__file__).resolve().parent.parent).parse_args(argv)
    if args.tag and not STABLE_TAG_INPUT_RE.match(args.tag):
        sys.stderr.write(
            f"Error: --tag must be an exact stable release tag matching vX.Y.Z (got '{args.tag}')\n"
        )
        return 2
    try:
        upstream_dir = verify_upstream_repo(args.upstream_dir)
    except RuntimeError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    overlay_dir = args.overlay_dir.resolve() if args.overlay_dir.exists() else args.overlay_dir
    try:
        if args.overlay_check_ref is not None:
            return check_overlay_compatibility(upstream_dir, overlay_dir, args.overlay_check_ref)
        return _run_sync(args, upstream_dir, overlay_dir)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        cmd = " ".join(exc.cmd) if isinstance(exc.cmd, list) else str(exc.cmd)
        sys.stderr.write(f"Error: git command failed ({cmd}){f': {detail}' if detail else ''}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
