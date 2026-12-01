---
name: code-review
description: "结合门禁进行模型交叉代码审查，首选 Codex GPT-6.1 Sol，故障时用默认模型独立兜底，支持授权修复及最多三次审查。"
allowed-tools: Read, Glob, Grep, Bash(codex exec *)
---

# Code Review

插件根目录：`${CLAUDE_PLUGIN_ROOT}`。

先读 [共享规约](../../references/cross-review.md)，使用 [输入模板](../../references/review-prompt.md) 和 [JSON 契约](../../references/review-schema.json)，共享设计审查的降级、计数、问题关闭和审批规则。

同时读取 [实现与数据流规范](../../rules/implementation-discipline.md)；FBR/core-ng 项目再读 [Java 边界规范](../../rules/fbr-java-boundaries.md)。沿全调用链检查重复 Request/View/Entity 构造、JSON/Map copy、输入修改、回放/响应来源、跨 interface 依赖及真实校验边界；有稳定业务职责的 Command 不作为冗余删除。

```text
/core-ai-harness:code-review [基线分支或文件范围] [--fix]
```

本次请求：$ARGUMENTS

仅 review 时候选只读；用户已授权实现/修复、传 --fix 或处于已批准的 develop 实现阶段，才自动修复与复审。单独审查现有变更不强制补做设计审批；没有设计资料时如实说明，不编造批准记录。

## 真实变更

1. 读取需求、可用的批准设计、适用项目指令，以及已有任务状态和 CR- 台账。
2. 记录明确 Git 基线，不猜测 main/master。候选包含范围内的分支变更、staged、unstaged 和 untracked 文件及相关调用方，不只看局部 diff。保留用户已有无关改动并列出排除范围。
3. 保存内容指纹与 scope.md，审查期间冻结候选，审批前确认版本。审查材料目录排除出业务范围，不擅自改 .gitignore、暂存或提交。

## 检查与审查

主会话运行项目适用测试与 gates，在 checks.md 记录命令、退出码、结果和跳过原因。Java 沿用现有 runner；`--scope changed` 覆盖 staged、unstaged、untracked 的当前工作树内容，分支内已提交候选仍须显式传完整清单。

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/_lib/gate_runner.py" \
  --scope files --files "候选Java文件的逗号分隔清单" --json
```

默认读取项目 profile，仅覆盖时传 --profile。已知当前会话 ID 时附加 --session-id，同步对应门禁状态。退出码 1 为代码违规，2 为执行失败或 required 门禁缺失；result=incomplete、skipped、not_run 都不是通过。非 Java 项目运行实际适用检查。

准备完整 input-rN.md 后按共享规约调用真实 Codex / gpt-6.1-sol。审查需求/批准设计一致性、正确性、安全权限、数据写入、并发幂等、异常恢复、兼容回归、架构边界、性能和必要测试。引用真实文件行号、触发条件和影响，区分缺陷与偏好。

## 修复、复审与审批

- 访问故障才切换原生 review-fallback，不传 model；本阶段后续保持兜底。负面意见或测试失败不触发降级。
- 作者逐项回应并在授权范围修复，运行相关必要检查后再独立复审。保留 CR- 编号；作者声明、漏提或降级都不能关闭问题。
- code 阶段初审加复审最多 3 次，与 design 分别计数。审查后额外修改须复审；无剩余次数则 needs_attention，不能把未复审修复标为通过。
- 关键证据齐备、无开放 blocker/major、required 检查通过且代码版本一致时生成 code/approval.md，停在 awaiting_approval。保留每轮报告、变更摘要、台账、测试及未验证项，注明真实模型和降级原因，等待人工决定后续操作。
