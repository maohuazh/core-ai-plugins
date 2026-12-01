# Core AI Harness

Claude Code 插件：以原生 Skill 和审查子代理组织设计、实现与交叉 review，配合现有 gates 检查代码。版本 **0.2.1**。

运行时只用 Claude Code 和 Codex CLI 完成模型协作；已有 Python hooks、Git、ast-grep 和项目测试工具继续承担本地检查，不新增模型编排执行器或后台服务。

## 双阶段工作流

```text
需求 → 设计 → 交叉审查/自动修订（初审加复审最多 3 次）
                       ↓
                 人工批准当前设计
                       ↓
实现 → 测试/gates → 交叉代码审查/自动修复（初审加复审最多 3 次）
                                  ↓
                            人工批准当前代码
```

| 职责 | 工具与模型 |
|---|---|
| 设计、实现、修改和协调 | 当前 Claude Code 主会话，推荐预先配置 DeepSeek V4.1 Flash |
| 首选独立审查 | Codex CLI / `gpt-6.1-sol`，high 推理，只读沙箱 |
| Codex 不可访问时 | Claude Code 原生 `review-fallback` 子代理，不固定 model，遵循本机默认选择 |
| 业务决定 | 设计和代码各阶段收敛后，人工审批对应版本 |

两阶段分别计数。每阶段初审一次、最多两次复审，修复、降级、重新调用 Skill 和上下文压缩不清零。通过可提前结束；上限未收敛时集中报告未决项。

仅访问故障触发兜底，包括 CLI 不存在、网络/认证/额度/限流、服务/模型不可用及超时。失败调用由兜底补成本次审查，不另获额度；切换后该阶段后续保持兜底。下一阶段可以重新尝试 Codex。正常负面意见、测试失败和证据不足不触发降级。

兜底使用独立上下文，报告实际可确认模型及故障原因。与作者相同时注明“同模型独立上下文审查”；不能标成 GPT 或跨模型通过。

## 加载和使用

本地开发加载当前 checkout：

```bash
claude --plugin-dir /path/to/core-ai-plugins/core-ai-harness
```

然后在 Claude Code 中：

```text
/core-ai-harness:develop 读取 requirements.md，设计并实现本次需求
/core-ai-harness:design-review docs/design.md --fix
/core-ai-harness:code-review --fix
```

`develop` 自动推进设计、审查与授权修改，停在设计审批；获批准后继续实现、测试、代码审查与修复，最后停在代码审批。已有明确批准直接沿用，不重复请求。单独 design-review/code-review 默认只读审查；已授权修订/修复或传 --fix 才修改。

需要使用已发布的 marketplace 版本时，在 Claude Code 中执行：

```text
/plugin install core-ai-harness --marketplace maohuazh/core-ai-plugins
```

本地改动须提交发布后才会进入远端安装版本；本次源码修改不会自动更新已安装插件缓存。开发验证优先用 --plugin-dir。

## 审查材料和审批

任务记录默认放在目标项目 `docs/reviews/<task-id>/`，包含 requirements.md、state.json，以及 design/code 各自的版本、审查输入、每轮报告、作者回应、问题台账和 approval.md。用户有既定路径时沿用。

- 审查绑定真实输入版本，代码范围覆盖任务内的 staged/unstaged/untracked 和分支变更，记录基线、内容指纹及排除项。
- 问题采用 DR-/CR- 稳定编号。作者不能自行关闭；遗漏或降低未关闭问题等级不能绕过门槛。
- 只有关键证据齐备、无开放 blocker/major、本阶段必需检查通过且版本一致，才进入 awaiting_approval。
- ready、CLI 退出码 0、gates 通过都不等于人工批准。审查后的修改需要复审；无剩余次数则报告未复审。
- 最终审批集中展示候选方案/代码、修改摘要、问题闭环、每次模型、降级情况、实际检查和未决项。

规则的唯一详细来源是 [交叉审查规约](references/cross-review.md)，配套 [输入模板](references/review-prompt.md)、[结构化报告契约](references/review-schema.json) 和 [状态/台账/审批模板与一致性检查](references/review-records.md)。

这是原生模型工作流，不提供不可绕过的审批状态机。权限设置控制工具访问；阶段批准和问题关闭依赖模型遵循规约及人工最终审核。不得把本地校验或模型一致意见当成运行正确性的证明。

## 一次配置，减少中途权限确认

Codex 需要已有登录或 API 访问权限，作者模型在启动 Claude Code 前配置。插件不修改全局模型、密钥、API 地址或权限设置。

按项目现有规则预授权所需读写、`codex exec`、只读 Git/CodeGraph、门禁与必要测试命令。Skill 的 allowed-tools 只对调用当轮生效，不覆盖 deny/组织策略；人工回复批准后，需要沿用项目/会话权限设置。文件编辑授权本身不区分设计和实现阶段，不能把它误认为审批隔离。

纯 Plan 模式限制文件写入，不适合直接完成本工作流的文稿修订；使用已获授权的普通会话和必要工具权限。访问被策略禁止时保留诊断，使用已授权兜底；不绕过限制，不开启全局无权限检查模式。

## 原有门禁

```text
/core-ai-harness:gates
/core-ai-harness:gate-check src/main/java/MyService.java
/core-ai-harness:gate-install
```

支持 default/fbr profile、Java FP/shape AST 规则、安全模式扫描，以及配置后的 lint/error-prone/build。`gate-install` 将规则安装到 `.claude/rules/core-ai-harness/`，保留已有不同内容并报告冲突，创建 `.claude/gates.toml`；FBR JAR 仍通过已有 --kit 部署。

PostToolUse 只运行快速 AST/安全检查，深度 lint/error-prone/build 留给显式门禁或 code-review。它在 Java Edit/Write **之后**报告问题，不能撤销已经完成的编辑，也不是 Git 提交拦截器。Stop 在本轮回复结束时提醒遗留 gate 错误，并有防循环保护。SessionStart 注入项目、规则及审查工作流入口；hooks 不调用模型、不负责审查循环。

代码审查保留 gate 的实际状态，skipped/未执行不能冒充通过。完整候选中的 Java 文件用 --scope files 显式传给 runner；其 --scope changed 合并 staged、unstaged、untracked 的当前工作树内容，不能替代分支内已提交候选的审查。

门禁退出码与会话提醒同步、required/可选依赖、旧规则迁移详见 [门禁结果说明](docs/gate-results.md)。

## 组件

```text
.claude-plugin/  插件与 marketplace 清单
skills/          develop、design-review、code-review 和原有四个辅助 Skill
agents/          review-fallback 原生审查子代理
references/      共享规约、输入模板与 JSON Schema
rules/           编码规范与 review-workflow
hooks/           原有事件与 gates 集成、会话入口提示
gates/           现有检查和安装程序
docs/            命令索引
tests/           本地接线、命令契约、门禁测试与行为试跑场景
```

完整索引：[Skills](skills/README.md)、[命令](docs/commands.md)、[规则](rules/README.md)、[Hooks](hooks/README.md)。

编码规范补充了 [实现与数据流](rules/implementation-discipline.md) 和 [FBR/core-ng 边界](rules/fbr-java-boundaries.md)：输入只读、逐字段映射、减少纯搬运中间态、保留有职责的 Command、复用框架及独立 interface。已接入 develop、两类 review、审查输入和 SessionStart，随 gate-install 安装。提炼依据和边界见 [Claude Code 会话纠正分析](references/session-corrections-5dc939e5.md)；不将自然语言规范冒充自动 AST 门禁。

## 依赖与验证

- Claude Code CLI（使用支持插件、Skill、原生子代理的版本）。
- Codex CLI 支持 exec、--model、--sandbox、--output-schema 和 --output-last-message；不可用时原生默认模型兜底。
- Python 3.11+ 用于已有 hooks/gates；ast-grep 用于 Java AST 检查；项目自己的构建/测试依赖。

```bash
claude plugin validate /path/to/core-ai-plugins/core-ai-harness
claude plugin validate /path/to/core-ai-plugins/core-ai-harness/.claude-plugin/plugin.json
cd /path/to/core-ai-plugins/core-ai-harness
python3 -m unittest discover -s tests
```

本地验证覆盖 hook 原生输出、带空格插件路径、规则安装、子代理默认模型与只读工具、共享引用，以及真实命令模板的参数/输入交接。命令契约测试使用捕获 argv 的假 Codex，不发模型请求。真实模型行为验收见 [试跑场景](tests/review-scenarios.md)，不能将这些本地测试称为跨模型成功试跑。

0.2.1 增加失败传播、构建失败、文件范围、profile/目录、规则保留、路径排除及会话并发等回归验证，当前 102 项 unittest 通过。另完成真实 Codex 审查→修复→复审→等待审批、新会话恢复，以及带合成历史/故障注入的第三轮原生兜底停止试跑，详见 [实际验收记录](tests/evidence/2026-10-31/README.md)；记录保留模型身份未知及同模型兜底的限制。

## 官方参考

- [Claude Code Skills](https://code.claude.com/docs/en/skills)
- [Claude Code Subagents](https://code.claude.com/docs/en/sub-agents)
- [插件清单](https://code.claude.com/docs/en/plugins-reference) 与 [Hooks](https://code.claude.com/docs/en/hooks)
- [Codex 非交互模式](https://learn.chatgpt.com/docs/non-interactive-mode)

MIT License。
