<a id="top"></a>

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.svg">
  <img alt="oh-my-ragflow — Non-invasive enterprise extension platform for RAGFlow" src="docs/assets/hero-light.svg" width="100%">
</picture>

<p>
  <a href="https://github.com/Sanderhoff-alt/oh-my-ragflow/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Sanderhoff-alt/oh-my-ragflow/ci.yml?branch=main&style=flat-square&label=CI&labelColor=21262d&color=059669"></a>&nbsp;
  <a href="https://github.com/infiniflow/ragflow/releases/tag/v1.0.0"><img alt="RAGFlow Baseline" src="https://img.shields.io/badge/RAGFlow-v1.0.0-2563eb?style=flat-square&labelColor=21262d"></a>&nbsp;
  <a href="#engineering-principles"><img alt="Upstream Edits" src="https://img.shields.io/badge/upstream%20edits-0-059669?style=flat-square&labelColor=21262d"></a>&nbsp;
  <a href="docs/extension-points.md"><img alt="Go EE Overlay" src="https://img.shields.io/badge/Go%20EE-overlay-0284c7?style=flat-square&labelColor=21262d"></a>
</p>

<p>
  <strong>English</strong> &nbsp;·&nbsp; <a href="README.zh-CN.md">简体中文</a>
</p>

<p>
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="#current-status">Status</a> &nbsp;·&nbsp;
  <a href="#quick-start">Quick Start</a> &nbsp;·&nbsp;
  <a href="#documentation">Docs</a> &nbsp;·&nbsp;
  <a href="#engineering-principles">Principles</a> &nbsp;·&nbsp;
  <a href="#contributing">Contributing</a>
</p>

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/bento-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/bento-light.svg">
    <img alt="oh-my-ragflow Key Capabilities" src="docs/assets/bento-light.svg" width="100%">
  </picture>
</p>

## Architecture

Layered non-invasive assembly from Admin and Tenant clients and the React `web/src/ee/` overlay into an isolated `build/ragflow` Go EE server (`upstream/ragflow` + 19-package `ee-baseline` + trampolines), routing platform traffic through the loopback LiteLLM gateway (`127.0.0.1:4000`) while tenant-owned BYOK traffic bypasses the gateway physically at `$0.00` platform spend.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/architecture-light.svg">
    <img alt="oh-my-ragflow System Architecture" src="docs/assets/architecture-light.svg" width="100%">
  </picture>
</p>

## Current Status

> [!NOTE]
> **Upstream Baseline**: RAGFlow [`v1.0.0`](https://github.com/infiniflow/ragflow/releases/tag/v1.0.0), commit `db1cd5929a7885a3074547791f5ecc4d2f891739` (tracked as a read-only Git submodule with zero core edits).
>
> **Development Stage**: The project is under active development and may undergo aggressive, breaking refactoring; backward compatibility with earlier versions is not a goal at this stage. See each extension's README for its scope and implementation status.

| Component | Status | Capabilities | Docs |
| :--- | :---: | :--- | :--- |
| [**model-platform**](extensions/model-platform/README.md) | ![Production Ready](https://img.shields.io/badge/Production%20Ready-059669?style=flat-square) | Loopback LiteLLM gateway (`127.0.0.1:4000`), 7 managed model types, dynamic catalog & fan-out rollouts, tenant protection guards, `$0.00` BYOK bypass, authoritative metering, emergency key rotation, Admin UI | [README](extensions/model-platform/README.md)&nbsp;·&nbsp;[Admin Guide](extensions/model-platform/docs/admin-guide.md)&nbsp;·&nbsp;[User Guide](extensions/model-platform/docs/user-guide.md)&nbsp;·&nbsp;[API Reference](extensions/model-platform/docs/api-reference.md) |

## Quick Start

### 1. Clone & Initialize Submodule

```sh
git clone https://github.com/Sanderhoff-alt/oh-my-ragflow.git
cd oh-my-ragflow
git submodule update --init
```

### 2. Assemble & Build Overlay

```sh
# Assemble isolated build/ragflow workspace (keeps upstream/ragflow 100% pristine)
./extensions/model-platform/scripts/apply-overlay.sh

# Build Enterprise Go server (ee) and React web frontend
(cd build/ragflow && RAGFLOW_GO_TAGS=ee bash build.sh --go)
(cd build/ragflow/web && npm ci && VITE_RAGFLOW_ENTERPRISE=false npm run build)
```

> [!TIP]
> **Model Platform Deployment**: To configure and start the loopback LiteLLM gateway (`127.0.0.1:4000`), provision tenant virtual keys, and onboard platform models, see the [Model Platform README](extensions/model-platform/README.md) and [Admin & Operator Guide](extensions/model-platform/docs/admin-guide.md).

### 3. Run Non-Invasive Audit & Tests

```sh
# Verify upstream/ragflow remains pristine and overlay seams are compliant
bash extensions/model-platform/scripts/audit-non-invasive.sh

# Type-check and run isolated frontend extension tests (zero exclusions)
node ci/run-extension-web-tests.cjs

# Run model-platform backend unit and integration tests in the assembled workspace
(cd build/ragflow && CGO_ENABLED=0 go test -v -count=1 -tags ee ./extensions/model-platform/...)
```

## Documentation

| Category | Document | English | 简体中文 |
| :--- | :--- | :--- | :--- |
| **Architecture** | RAGFlow Extension Points & Integration Rules | [extension-points.md](docs/extension-points.md) | [extension-points.zh-CN.md](docs/extension-points.zh-CN.md) |
| **Extension** | `model-platform` Overview | [README.md](extensions/model-platform/README.md) | [README.zh-CN.md](extensions/model-platform/README.zh-CN.md) |
| **Operations** | Admin & Operator Guide | [admin-guide.md](extensions/model-platform/docs/admin-guide.md) | [admin-guide.zh-CN.md](extensions/model-platform/docs/admin-guide.zh-CN.md) |
| **Usage** | Tenant & User Guide | [user-guide.md](extensions/model-platform/docs/user-guide.md) | [user-guide.zh-CN.md](extensions/model-platform/docs/user-guide.zh-CN.md) |
| **API** | Admin & App Guard API Reference | [api-reference.md](extensions/model-platform/docs/api-reference.md) | [api-reference.zh-CN.md](extensions/model-platform/docs/api-reference.zh-CN.md) |
| **Design** | Model Platform Architecture & ADRs | [architecture.md](extensions/model-platform/architecture.md) | [architecture.zh-CN.md](extensions/model-platform/architecture.zh-CN.md) |
| **Design** | Engineering Design Reference | [implementation-plan.md](extensions/model-platform/implementation-plan.md) | [implementation-plan.zh-CN.md](extensions/model-platform/implementation-plan.zh-CN.md) |

## Directory Structure

```text
extensions/              Independent extensions, overlays, gateways, tests, and docs
docs/                    Shared architecture conventions and vector diagram assets
ci/                      CI scripts, test runners, and pinned upstream exclusion manifests
upstream/ragflow/        Read-only official RAGFlow submodule pinned to v1.0.0 (db1cd59)
build/                   Generated isolated build workspace (ignored by Git)
```

Build workspace assembly is automated via `extensions/model-platform/scripts/apply-overlay.sh`. Builds apply overlays into `build/ragflow`, keeping `upstream/ragflow/` 100% clean and pristine.

## Engineering Principles

| Principle | Rule |
| :--- | :--- |
| **Keep upstream untouched** | Do not modify the upstream kernel. Prefer existing extension points, overlays, public APIs, and independent services. |
| **Evaluate mature OSS first** | Before implementing a major feature, evaluate whether a widely adopted and actively maintained open-source project can serve as a core building block (functional fit, licensing, maintenance cost, architectural compatibility against pinned versions). Implement in-house when no suitable option exists. |
| **Stay focused** | Keep extensions focused; handle unrelated upstream issues separately. |
| **Review feedback critically** | Evaluate review feedback against the code, the change's objective, and its intended scope. Respectfully challenge feedback with evidence; fix valid issues introduced by the change and document valid out-of-scope items for separate follow-up. |
| **Bilingual documentation** | Keep documentation in English and Simplified Chinese, with extension-specific details under the corresponding extension directory. |

See [RAGFlow extension points](docs/extension-points.md) for the shared integration rules and upstream seams.

## Contributing

Please write issue titles, pull request titles and descriptions, and Git commit messages in English.

### Git Commit Convention

- Use a concise Conventional Commits subject line (`type(scope): summary`, or `type: summary` when repo-wide), separated from the body by a blank line.
- Write a detailed commit body explaining the problem or context and the key changes. A subject-only commit is not sufficient for substantive changes.
- Wrap every line (subject and body) at **80 characters** maximum. Exempt unbreakable tokens such as URLs or raw command/log lines only when wrapping would break them; keep standard prose and bullet lines strictly within 80 characters.

### Pull Request Convention

- Write PR descriptions in the style of a concise design document using [`.github/pull_request_template.md`](.github/pull_request_template.md): clearly explain the background and problem statement, design approach, key decisions and trade-offs, and verification.
- Prefer visual presentation—architecture/flow/sequence diagrams (Mermaid), comparison tables, and structured formulas where they clarify behavior—over walls of prose.
- Verify that all Markdown, Mermaid diagrams, tables, and LaTeX math expressions render cleanly on GitHub before requesting review.

### CI Principles

The CI pipeline runs three independent jobs in parallel on free standard GitHub-hosted runners (`go-build-and-unit`, `web`, and `model-platform`), with no `needs` dependencies between them—each job assembles its own `build/ragflow` workspace via `apply-overlay.sh`, and a failure in one job does not block the others from running.

```mermaid
flowchart LR
    Trigger["Push / Pull Request"]

    subgraph GoJob["go-build-and-unit"]
        G1["apply-overlay.sh"] --> G2["Build Go server (ee)"] --> G3["Upstream Go unit tests (ee)"]
    end

    subgraph WebJob["web"]
        W1["apply-overlay.sh"] --> W2["Overlay lint, type-check & extension tests"] --> W3["Build frontend"] --> W4["Upstream web test subset"]
    end

    subgraph MPJob["model-platform"]
        M1["Non-invasive compliance audit"] --> M2["apply-overlay.sh & start live gateway"] --> M3["Extension backend unit & E2E tests (ee)"]
    end

    Trigger --> G1
    Trigger --> W1
    Trigger --> M1
```

- **Current coverage:** Enterprise Go build and unit tests, frontend build and tests (including isolated extension type-checking and zero-exclusion unit tests), the `model-platform` non-invasive compliance audit (verifying the upstream submodule remains pristine), and live-gateway backend unit and E2E integration tests. Upstream integration, API, SDK, and model-backed tests are not yet included.
- **Explicit coverage boundaries:** Test jobs may be split to fit runner resource limits; unavailable or skipped checks must be reported explicitly, not counted as passing.
- **Isolation from upstream exclusions:** Upstream web tests exclude only the commit-pinned known failures listed in [`ci/upstream-web-known-failures.json`](ci/upstream-web-known-failures.json). CI reports each exclusion and requires all other discovered tests to pass; extension tests run in dedicated steps with zero exclusions and never share this list.
- **Behavioral test expectations:** Substantive backend and frontend changes should add or update behavioral tests in the same PR—covering user-facing behavior, state transitions, access/safety boundaries, API contracts, and bug regressions—rather than fragile snapshots, styling assertions, or trivial static declarations.

---

<p align="center">
  Built non-invasively on RAGFlow v1.0.0 &nbsp;·&nbsp; <a href="#top">Back to top ↑</a>
</p>
