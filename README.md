# Portable L5 AI Coding Harness (`clove506/boot`)

一套**可复制、可迁移、零侵入、模型无关**的 L5 级 AI Coding 工程体系，面向 Java / Spring Boot 后端（内置国际支付资金安全领域包 `payment-safety`），覆盖完整 7 阶段：

`需求 -> 功能与影响分析 -> 方案与降级设计 -> Coding -> 边界用例 + 异常注入 -> 3 层静态安全 Code Review -> 本地 CD 部署与自动回滚演练`

---

## 核心架构

```text
boot/
├── ai-harness/                        # 可独立安装、可带走的个人核心资产包 (`pip install -e ./ai-harness`)
│   ├── pyproject.toml                 # 暴露全局命令 `ai-harness`
│   ├── src/ai_harness/
│   │   ├── cli.py                     # init | run | eval | distill | bench | metrics
│   │   ├── detector.py                # 自动探测 Maven/Gradle、JDK、Actuator、Docker、CD 模式
│   │   ├── config.py                  # 3 层叠加引擎 (内置 < ~/.ai-harness/packs < 仓库 .ai-harness)
│   │   ├── runners/                   # 混合双轨执行器 (offline / openai / codex / claude / gemini)
│   │   ├── verifiers/                 # 确定性门禁 (schema / build-test / 声明式静态扫描 / 多模式 CD)
│   │   ├── pipeline.py                # 7 阶段状态机 + 分支隔离 + 失败快照捕获 + 成本账本
│   │   ├── distiller.py               # 自动脱敏（包名/订单号/邮箱/IP/密钥）并沉淀至个人领域包
│   │   └── bench.py                   # 跨模型 / 跨 Runner 跑分对比
│   └── packs/
│       ├── _builtin/                  # 通用 7 阶段 Skill 契约
│       ├── java-spring/               # 通用 Java / Spring 静态规则与 Eval
│       └── payment-safety/            # 国际支付资金安全规则 (FIN-001..005) 与 Eval
└── payment-service/                   # 零侵入接入示例靶场 (Java 21 + Spring Boot 3.4)
    ├── pom.xml
    ├── src/...
    └── .ai-harness/                   # 仅放轻量声明式配置、项目专属 Eval 与需求
        ├── project.json
        ├── requirements/REQ-001.json
        └── evals/EVAL-LOCAL-001-boundary.json
```

---

## 快速开始（迁移到任意 Java 仓库仅需 30 秒）

### 1. 全局安装 `ai-harness` CLI

```bash
pip install -e ./ai-harness
```

### 2. 零侵入接入任意 Java / Spring Boot 仓库

```bash
cd /path/to/any-java-repo
ai-harness init --packs java-spring,payment-safety
```

自动生成 `.ai-harness/project.json`（自动识别 Maven/Gradle、构建测试命令与 CD 模式 `local_jar / docker / ci_only / dry_run`）。

### 3. 运行 7 阶段 L5 流水线

```bash
# 离线零成本跑通全链路（含真实 JAR 启动、健康检查、故障注入探测与自动回滚演练）
ai-harness --repo payment-service run \
  --req .ai-harness/requirements/REQ-001.json \
  --runner offline \
  --auto-approve-cd

# 接入本机 Coding CLI（Codex / Claude Code / Gemini CLI），可开启 --branch-isolate 自动切分支
ai-harness --repo /path/to/repo run --req REQ-102.json --runner codex --branch-isolate
```

### 4. 踩坑脱敏蒸馏到个人资产包（不泄露公司代码）

```bash
# 预览脱敏后的 Eval 草案（去掉公司包名、订单号、邮箱、IP、密钥）
ai-harness --repo payment-service distill --demo-incident --pack payment-safety

# 确认写入个人长期资产包 ~/.ai-harness/packs/payment-safety/evals/
ai-harness --repo payment-service distill --demo-incident --pack payment-safety --yes
```

### 5. 3 层叠加 Eval 回归、防漂移巡检、跨模型对比与成本账本

```bash
ai-harness --repo payment-service doc-audit --fix
ai-harness --repo payment-service eval
ai-harness --repo payment-service bench --pack payment-safety --runners offline
ai-harness --repo payment-service metrics
```

---

## v0.3 强制工程约束（机器门禁，不靠自觉）

| 约束维度 | 实现位置 | 强制机制 |
|---|---|---|
| **Smart Zone 上下文与 Effort 预算** | `packs/_builtin/skills.json` + `governance_gate.py` | 每阶段声明 `effort_level`（`low/medium/high`，禁止盲目拉满）与 `max_context_tokens`；超限直接阻断 |
| **统一领域词典（Glossary）** | `packs/payment-safety/glossary.json` | 强制 Stages `01-03` 校验，出现混淆别名（如把 `Refund` 写成 `chargeback`、把 `UNKNOWN_TIMEOUT` 写成 `safe_to_retry`）直接失败 |
| **Merge Danger 风险分级** | `governance_gate.py` + `pipeline.py` | 自动将改动文件分级为 `LOW / MEDIUM / CRITICAL`；触碰账本/幂等/状态机/限流等核心文件自动升级为 `CRITICAL` 并强制 CD 人工审批 |
| **防熵增静态规则** | `packs/java-spring/rules.json` | 新增拦截硬编码外部 URL（`JAVA-003`）与硬编码密钥/Token（`JAVA-004`），并配齐负向 Eval 回归用例 |
| **防漂移模块地图与文档巡检** | `ai-harness doc-audit` | 对比 `.ai-harness/module_map.json` 与真实源码树并扫描失效 Markdown 本地链接，已接入 GitHub Actions CI 门禁 |
| **并发工作区隔离** | `ai-harness run --worktree-isolate` | 在独立 `git worktree` 中执行多 Agent 改造，避免互相踩文件 |
