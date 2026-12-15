<a id="top"></a>

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.svg">
  <img alt="oh-my-ragflow — 面向 RAGFlow 的非侵入式企业级扩展平台" src="docs/assets/hero-light.svg" width="100%">
</picture>

<p>
  <a href="https://github.com/Sanderhoff-alt/oh-my-ragflow/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Sanderhoff-alt/oh-my-ragflow/ci.yml?branch=main&style=flat-square&label=CI&labelColor=21262d&color=059669"></a>&nbsp;
  <a href="https://github.com/infiniflow/ragflow/releases/tag/v1.0.0"><img alt="RAGFlow 基线" src="https://img.shields.io/badge/RAGFlow-v1.0.0-2563eb?style=flat-square&labelColor=21262d"></a>&nbsp;
  <a href="#工程原则"><img alt="上游改动" src="https://img.shields.io/badge/%E4%B8%8A%E6%B8%B8%E6%94%B9%E5%8A%A8-0-059669?style=flat-square&labelColor=21262d"></a>&nbsp;
  <a href="docs/extension-points.zh-CN.md"><img alt="Go EE 覆盖层" src="https://img.shields.io/badge/Go%20EE-overlay-0284c7?style=flat-square&labelColor=21262d"></a>
</p>

<p>
  <a href="README.md">English</a> &nbsp;·&nbsp; <strong>简体中文</strong>
</p>

<p>
  <a href="#整体架构">整体架构</a> &nbsp;·&nbsp;
  <a href="#当前状态">当前状态</a> &nbsp;·&nbsp;
  <a href="#快速开始">快速开始</a> &nbsp;·&nbsp;
  <a href="#文档导航">文档导航</a> &nbsp;·&nbsp;
  <a href="#工程原则">工程原则</a> &nbsp;·&nbsp;
  <a href="#贡献指南">贡献指南</a>
</p>

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/bento-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/bento-light.svg">
    <img alt="oh-my-ragflow 核心能力矩阵" src="docs/assets/bento-light.svg" width="100%">
  </picture>
</p>

## 整体架构

从管理员与租户客户端以及 React `web/src/ee/` 覆盖层出发，在隔离生成的 `build/ragflow` 工作区中将只读 `upstream/ragflow`、19 包 `ee-baseline` 与蹦床文件组装为 Go EE 服务端；平台模型流量经由本地回环 LiteLLM 网关（`127.0.0.1:4000`）统一隔离与计量，租户自持 BYOK 流量则物理绕过网关，产生 `$0.00` 平台消费。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/architecture-light.svg">
    <img alt="oh-my-ragflow 整体系统架构" src="docs/assets/architecture-light.svg" width="100%">
  </picture>
</p>

## 当前状态

> [!NOTE]
> **适配基线**：RAGFlow [`v1.0.0`](https://github.com/infiniflow/ragflow/releases/tag/v1.0.0)，提交 `db1cd5929a7885a3074547791f5ecc4d2f891739`（以只读官方 Git submodule 跟踪，上游内核零改动）。
>
> **开发阶段**：项目正处于积极开发阶段，可能进行激进的破坏性重构；现阶段不考虑与之前版本的向后兼容性。各扩展的范围与实现状态参见对应的 README。

| 模块 | 状态 | 核心能力 | 文档 |
| :--- | :---: | :--- | :--- |
| [**model-platform**](extensions/model-platform/README.zh-CN.md) | ![Production Ready](https://img.shields.io/badge/Production%20Ready-059669?style=flat-square) | 回环 LiteLLM 网关（`127.0.0.1:4000`）、7 类托管模型、动态目录与扇出下发、租户保护守卫、`$0.00` BYOK 物理直连、权威计量审计、紧急密钥轮换、管理控制台 UI | [README](extensions/model-platform/README.zh-CN.md)&nbsp;·&nbsp;[管理员指南](extensions/model-platform/docs/admin-guide.zh-CN.md)&nbsp;·&nbsp;[用户指南](extensions/model-platform/docs/user-guide.zh-CN.md)&nbsp;·&nbsp;[API 参考](extensions/model-platform/docs/api-reference.zh-CN.md) |

## 快速开始

### 1. 克隆仓库并初始化上游 Submodule

```sh
git clone https://github.com/Sanderhoff-alt/oh-my-ragflow.git
cd oh-my-ragflow
git submodule update --init
```

### 2. 组装并构建覆盖层工作区

```sh
# 组装隔离的 build/ragflow 工作区（保持 upstream/ragflow 100% 纯净）
./extensions/model-platform/scripts/apply-overlay.sh

# 构建企业版 Go 服务端 (ee) 与 React 前端
(cd build/ragflow && RAGFLOW_GO_TAGS=ee bash build.sh --go)
(cd build/ragflow/web && npm ci && VITE_RAGFLOW_ENTERPRISE=false npm run build)
```

> [!TIP]
> **模型平台部署**：关于配置并启动回环 LiteLLM 网关（`127.0.0.1:4000`）、签发租户虚拟密钥以及上架平台模型，请参阅 [Model Platform README](extensions/model-platform/README.zh-CN.md) 与 [管理员与运维指南](extensions/model-platform/docs/admin-guide.zh-CN.md)。

### 3. 本地运行合规审计与测试

```sh
# 校验 upstream/ragflow 零改动及覆盖层接缝合规性
bash extensions/model-platform/scripts/audit-non-invasive.sh

# 运行前端扩展类型检查与零排除单元测试
node ci/run-extension-web-tests.cjs

# 在组装后的工作区中运行 model-platform 后端单元与集成测试
(cd build/ragflow && CGO_ENABLED=0 go test -v -count=1 -tags ee ./extensions/model-platform/...)
```

## 文档导航

| 分类 | 文档 | 简体中文 | English |
| :--- | :--- | :--- | :--- |
| **架构规范** | RAGFlow 扩展点与集成规则 | [extension-points.zh-CN.md](docs/extension-points.zh-CN.md) | [extension-points.md](docs/extension-points.md) |
| **扩展总览** | `model-platform` 简介 | [README.zh-CN.md](extensions/model-platform/README.zh-CN.md) | [README.md](extensions/model-platform/README.md) |
| **运维部署** | 管理员与运维指南 | [admin-guide.zh-CN.md](extensions/model-platform/docs/admin-guide.zh-CN.md) | [admin-guide.md](extensions/model-platform/docs/admin-guide.md) |
| **使用说明** | 租户与用户指南 | [user-guide.zh-CN.md](extensions/model-platform/docs/user-guide.zh-CN.md) | [user-guide.md](extensions/model-platform/docs/user-guide.md) |
| **接口契约** | 管理 API 与守卫中间件参考 | [api-reference.zh-CN.md](extensions/model-platform/docs/api-reference.zh-CN.md) | [api-reference.md](extensions/model-platform/docs/api-reference.md) |
| **设计文档** | Model Platform 架构设计与 ADR | [architecture.zh-CN.md](extensions/model-platform/architecture.zh-CN.md) | [architecture.md](extensions/model-platform/architecture.md) |
| **设计文档** | 工程设计参考 | [implementation-plan.zh-CN.md](extensions/model-platform/implementation-plan.zh-CN.md) | [implementation-plan.md](extensions/model-platform/implementation-plan.md) |

## 目录结构

```text
extensions/              独立扩展、覆盖层、网关配置、测试与扩展文档
docs/                    共享架构规范与矢量图资源
ci/                      CI 脚本、测试运行器与固定提交的上游排除清单
upstream/ragflow/        指向 v1.0.0 (db1cd59) 的官方 RAGFlow 只读 submodule
build/                   构建时生成的隔离工作区（Git 忽略）
```

构建工作区组装已通过 `extensions/model-platform/scripts/apply-overlay.sh` 自动化实现。构建时在 `build/ragflow` 中应用覆盖层，保持 `upstream/ragflow/` 100% 纯净未修改。

## 工程原则

| 原则 | 约束 |
| :--- | :--- |
| **不修改上游内核** | 优先使用已有扩展点、覆盖文件、公开 API 和独立服务。 |
| **优先评估成熟开源方案** | 实现重大功能前，评估广泛使用且持续维护的开源项目能否作为核心支撑（综合考虑功能适配、许可证、维护成本和固定版本架构兼容性）；没有合适方案时再自行实现。 |
| **保持扩展范围聚焦** | 聚焦当前扩展边界，无关的上游问题单独处理。 |
| **审慎评估评审意见** | 根据代码、变更目标和既定范围审慎评估评审意见，鼓励基于证据、以尊重的方式质疑；修复当前变更引入的有效问题，将有效但超出范围的问题单独记录跟进。 |
| **双语文档** | 文档保持英文和简体中文双语；扩展专属内容放在对应扩展目录中。 |

共同的集成规范与上游接缝见 [RAGFlow 扩展点](docs/extension-points.zh-CN.md)。

## 贡献指南

请使用英文撰写 Issue 标题、Pull Request 标题与描述以及 Git 提交信息。

### Git 提交信息规范

- 使用简洁的 Conventional Commits 标题行（`type(scope): summary`，全仓库范围变更可使用 `type: summary`），并与正文之间保留一个空行。
- 正文须内容详细，说明问题或背景以及关键变更；实质性变更不应只有标题行。
- 每行（含标题行与正文）长度不超过 **80 个字符**。仅在换行会破坏完整性的极少数场景（如长 URL 或原始命令/日志）可豁免，常规叙述与列表行必须严格控制在 80 字符以内。

### Pull Request 描述规范

- 参照 [`.github/pull_request_template.md`](.github/pull_request_template.md) 按设计文档风格撰写：讲清楚背景与问题、设计思路、关键决策与取舍，以及验证方式。
- 优先使用图表展示（Mermaid 架构图/流程图/时序图、对比表格、必要的公式等）以清晰表达系统行为，避免大段纯文字堆砌。
- 提交评审前检查所有 Markdown、Mermaid 图表、表格和 LaTeX 数学公式在 GitHub 页面的实际渲染效果。

### CI 原则

CI 流水线在免费的 GitHub 标准托管 runner 上并行运行三个相互独立的任务（`go-build-and-unit`、`web` 和 `model-platform`），任务间没有 `needs` 依赖——每个任务各自通过 `apply-overlay.sh` 组装 `build/ragflow` 工作区，单个任务失败不会阻塞其余任务运行。

```mermaid
flowchart LR
    Trigger["Push / Pull Request"]

    subgraph GoJob["go-build-and-unit"]
        G1["apply-overlay.sh"] --> G2["构建企业版 Go 服务 (ee)"] --> G3["上游 Go 单元测试 (ee)"]
    end

    subgraph WebJob["web"]
        W1["apply-overlay.sh"] --> W2["Overlay lint、类型检查与扩展测试"] --> W3["构建前端"] --> W4["上游前端部分测试"]
    end

    subgraph MPJob["model-platform"]
        M1["非侵入合规审计"] --> M2["apply-overlay.sh 并启动真实网关"] --> M3["扩展后端单元与 E2E 测试 (ee)"]
    end

    Trigger --> G1
    Trigger --> W1
    Trigger --> M1
```

- **当前覆盖范围**：企业版 Go 构建与单元测试、前端构建与测试（含扩展前端独立类型检查与零排除单测）、`model-platform` 非侵入合规审计（验证上游 submodule 保持纯净）以及连接真实网关的后端单元与 E2E 集成测试。上游集成、API、SDK 和模型测试尚未纳入。
- **诚实披露覆盖边界**：可以拆分任务以适应 runner 资源限制；无法运行或被跳过的检查必须显式报告，不能计为通过。
- **扩展测试与上游排除相互隔离**：上游前端测试仅排除 [`ci/upstream-web-known-failures.json`](ci/upstream-web-known-failures.json) 中绑定固定提交的已知失败文件，CI 会逐项报告排除项并要求其余测试全部通过；扩展测试在独立步骤中零排除运行，绝不使用该排除清单。
- **行为测试要求**：实质性的前后端变更应在同一 PR 中同步新增或更新行为测试，覆盖用户可见行为、状态流转、权限与安全边界、API 契约及缺陷回归，避免脆弱的快照、样式断言或无意义的静态声明测试。

---

<p align="center">
  基于 RAGFlow v1.0.0 非侵入式构建 &nbsp;·&nbsp; <a href="#top">返回顶部 ↑</a>
</p>
