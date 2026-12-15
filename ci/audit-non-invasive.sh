#!/usr/bin/env bash
#
# audit-non-invasive.sh
# Repository-level non-invasive compliance audit for oh-my-ragflow.
#
# Gate 1: Verify upstream/ragflow submodule matches its pinned gitlink and
#         has zero staged, unstaged, or untracked modifications.
# Gate 2: Discover and execute extension-specific audit scripts under
#         extensions/*/scripts/audit-non-invasive.sh.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="${OH_MY_RAGFLOW_ROOT:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
UPSTREAM_DIR="${ROOT_DIR}/upstream/ragflow"
EXTENSIONS_DIR="${ROOT_DIR}/extensions"

CLEANLINESS_ONLY=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --cleanliness-only|-c)
      CLEANLINESS_ONLY=true
      shift
      ;;
    --help|-h)
      echo "Usage: $0 [--cleanliness-only|-c]"
      exit 0
      ;;
    *)
      echo "FATAL: Unknown option: $1 (supported: --cleanliness-only, -c, --help, -h)" >&2
      exit 1
      ;;
  esac
done

echo "======================================================================"
echo "          oh-my-ragflow Non-Invasive Compliance Audit"
echo "======================================================================"
echo "Project root : ${ROOT_DIR}"
echo "Upstream dir : ${UPSTREAM_DIR}"

AUDIT_FAILURES=0

# ---------------------------------------------------------------------------
# Gate 1: Upstream Submodule Non-Invasiveness & Cleanliness
# ---------------------------------------------------------------------------
echo ""
echo "--> Gate 1: Submodule Cleanliness & Git Diff Audit"

if [[ ! -d "${UPSTREAM_DIR}/.git" && ! -f "${UPSTREAM_DIR}/.git" ]]; then
  echo "[FAIL] Upstream submodule not initialized at ${UPSTREAM_DIR}" >&2
  echo "       Run: git submodule update --init --recursive" >&2
  exit 1
fi

PINNED_COMMIT="$(git -C "${ROOT_DIR}" rev-parse :upstream/ragflow 2>/dev/null || true)"
ACTUAL_COMMIT="$(git -C "${UPSTREAM_DIR}" rev-parse HEAD 2>/dev/null || true)"
if [[ -n "${PINNED_COMMIT}" && -n "${ACTUAL_COMMIT}" && "${PINNED_COMMIT}" != "${ACTUAL_COMMIT}" ]]; then
  echo "[FAIL] Upstream submodule commit differs from pinned gitlink:" >&2
  echo "       Pinned: ${PINNED_COMMIT}" >&2
  echo "       Actual: ${ACTUAL_COMMIT}" >&2
  AUDIT_FAILURES=$((AUDIT_FAILURES + 1))
else
  echo "[PASS] Upstream submodule matches pinned gitlink: ${ACTUAL_COMMIT:-<unknown>}"
fi

if ! git -C "${UPSTREAM_DIR}" diff --quiet; then
  echo "[FAIL] Upstream submodule has unstaged modifications:" >&2
  git -C "${UPSTREAM_DIR}" diff --stat >&2
  AUDIT_FAILURES=$((AUDIT_FAILURES + 1))
else
  echo "[PASS] git -C upstream/ragflow diff --quiet: zero unstaged changes."
fi

if ! git -C "${UPSTREAM_DIR}" diff --cached --quiet; then
  echo "[FAIL] Upstream submodule has staged modifications:" >&2
  git -C "${UPSTREAM_DIR}" diff --cached --stat >&2
  AUDIT_FAILURES=$((AUDIT_FAILURES + 1))
else
  echo "[PASS] git -C upstream/ragflow diff --cached --quiet: zero staged changes."
fi

SUBMODULE_PORCELAIN="$(git -C "${UPSTREAM_DIR}" status --porcelain)"
if [[ -n "${SUBMODULE_PORCELAIN}" ]]; then
  echo "[FAIL] Upstream submodule contains untracked or dirty files:" >&2
  echo "${SUBMODULE_PORCELAIN}" >&2
  AUDIT_FAILURES=$((AUDIT_FAILURES + 1))
else
  echo "[PASS] git -C upstream/ragflow status --porcelain: working tree clean."
fi

if [[ "${CLEANLINESS_ONLY}" == "true" ]]; then
  echo ""
  if [[ ${AUDIT_FAILURES} -eq 0 ]]; then
    echo ">>> SUBMODULE CLEANLINESS AUDIT: PASSED (0 issues) <<<"
    exit 0
  fi
  echo ">>> SUBMODULE CLEANLINESS AUDIT: FAILED (${AUDIT_FAILURES} issues) <<<" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Gate 2: Extension-Specific Non-Invasive Audit Scripts
# ---------------------------------------------------------------------------
echo ""
echo "--> Gate 2: Extension-Specific Compliance Audits"

EXT_AUDITS=()
if [[ -d "${EXTENSIONS_DIR}" ]]; then
  while IFS= read -r -d '' audit_script; do
    EXT_AUDITS+=("${audit_script}")
  done < <(find "${EXTENSIONS_DIR}" -mindepth 3 -maxdepth 3 -path "${EXTENSIONS_DIR}/*/scripts/audit-non-invasive.sh" -type f -print0 | LC_ALL=C sort -z)
fi

if (( ${#EXT_AUDITS[@]} == 0 )); then
  echo "[INFO] No extension-specific audit scripts found under extensions/*/scripts/audit-non-invasive.sh; skipped."
else
  for audit_script in "${EXT_AUDITS[@]}"; do
    rel_script="${audit_script#"${ROOT_DIR}/"}"
    echo "Running extension audit: ${rel_script}"
    if bash "${audit_script}"; then
      echo "[PASS] Extension audit passed: ${rel_script}"
    else
      echo "[FAIL] Extension audit failed: ${rel_script}" >&2
      AUDIT_FAILURES=$((AUDIT_FAILURES + 1))
    fi
  done
fi

echo ""
echo "======================================================================"
if [[ ${AUDIT_FAILURES} -eq 0 ]]; then
  echo ">>> NON-INVASIVE COMPLIANCE AUDIT: PASSED (0 issues) <<<"
  exit 0
fi
echo ">>> NON-INVASIVE COMPLIANCE AUDIT: FAILED (${AUDIT_FAILURES} issues) <<<" >&2
exit 1
