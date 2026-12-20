# Agent Autoloop 内部需求一站式接入包

本目录包含明天下载到公司内网即可直接安装、试跑的完整配套文件：

```text
agent-autoloop-kit/
├── README.md                          # 本安装与验收手册
├── board/
│   └── index.html                     # 轻量生产看板 + 等轴测全局流程图（双击即开，支持连接真实中台）
├── config/
│   ├── rules.example.json             # 4 类事件源 + 红线 askFirst + 主/替补 Agent + 大象 IM 规则模板
│   ├── repos.example.json             # 仓库知识库自动定位映射模板
│   └── config.example.json            # 大象 IM 通道插件配置模板
├── plugins/
│   └── daxiang/
│       └── channel.ts                 # 大象 IM 通道插件骨架（零外部依赖，符合 agent-autoloop 协议）
└── skills/
    └── internal-coding/
        └── SKILL.md                   # 内部编码 SOP（自动定位仓库、待拍板、交付回执、上线 SOP）
```

## 内网安装步骤（约 10 分钟）

### 1. 复制配置到 `~/.agent-autoloop/`

```bash
mkdir -p ~/.agent-autoloop/plugins/daxiang
cp config/rules.example.json ~/.agent-autoloop/rules.json
cp config/repos.example.json ~/.agent-autoloop/repos.json
cp config/config.example.json ~/.agent-autoloop/config.json
cp plugins/daxiang/channel.ts ~/.agent-autoloop/plugins/daxiang/channel.ts
```

将 `skills/internal-coding` 放到你所用 Agent 的 skills 目录（例如 Claude Code / Codex 对应的 skills 目录）。

### 2. 替换占位符

- `~/.agent-autoloop/rules.json`：把 `my-mac` 改成你的 worker 名，把 `REPLACE_WITH_YOUR_MIS` 改成你的 MIS / 回调 ID；
- `~/.agent-autoloop/config.json`：填入大象通道密钥（`agent-autoloop key new channel daxiang` 生成）与大象机器人/OpenAPI Webhook 地址；
- `~/.agent-autoloop/repos.json`：先填 1~2 个常用仓库作为种子（后续可由 Agent 自动补充）。

> **安全提醒**：真实密钥、Token、内网数据库密码请只放在本机 `secrets.env` 或 `config.json`，**切勿提交到 Git 仓库**。

### 3. 校验与试跑

```bash
agent-autoloop check
agent-autoloop emit task.new --subject "REQ-DEMO-1"
```

### 4. 启动生产工作台（无 CORS，实时流直连中台）

```bash
agent-autoloop key new owner board
node board/server.mjs
```

打开 `http://127.0.0.1:4173`，填入刚才生成的 Owner Key 即可实时接入：
- 自动通过同源代理订阅 `GET /v1/stream?after=<seq>` 实时事件流，断线自动重连；
- **4 个主视图**：`总览看板`（六列泳道 / 按 lane 分组）、`待我处理`（Linear 式分栏连续审批，`J`/`K` 切换）、`全局流程`、`规则与健康`（Agent 限流/替补、大象 IM 通道健康、规则暂停/恢复/立即运行、今日与 7 日费用）；
- 支持 **`⌘K` / `Ctrl+K` 命令面板**、真实 `why` 拉取、自定义回复/打回原因、结案与停止本轮。

## 4 步验收清单

1. `agent-autoloop check` 通过；
2. 注入一条真实需求/Bug，确认 Agent 自动定位目标仓库并在独立 `git worktree` 中改代码、跑测试；
3. 若命中 `askFirst` 红线或仓库歧义 → 生成 **「待拍板」** 卡片并推送大象 IM，选择后接回原会话继续；
4. 编码测试完成 → 生成 **「交付回执」** 卡片（含 **PR 链接 / 多仓库摘要 / 测试报告 / 内网 Wiki 外链 / 上线 SOP**），批准 Merge 并上线后核对线上版本 SHA 闭环。
