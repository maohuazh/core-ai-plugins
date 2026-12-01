---
name: develop
description: "推进需求到设计、实现和验收：设计与代码分别最多三次模型交叉审查，自动完成授权修改，收敛后提交人工审批。"
allowed-tools: Read, Write, Edit, Glob, Grep, Bash(codex exec *)
---

# 设计与代码双阶段开发

插件根目录：`${CLAUDE_PLUGIN_ROOT}`。

先读 [共享规约](../../references/cross-review.md)，按阶段读 [design-review](../design-review/SKILL.md) 或 [code-review](../code-review/SKILL.md)。当前主会话协调，只调用 Codex 和原生 review-fallback，不启动外部执行器或嵌套 Claude CLI。

设计和实现前读取 [实现与数据流规范](../../rules/implementation-discipline.md)；FBR/core-ng 项目再读 [Java 边界规范](../../rules/fbr-java-boundaries.md)，以目标项目约定核实适用项。方案列清关键对象链与各层职责，避免重复 copy、JSON/Map 中转及无依据的兼容层；输入保持只读，保留承担业务输入和稳定摘要的 Command。

```text
/core-ai-harness:develop <需求描述或需求文件路径>
```

本次任务：$ARGUMENTS

## 设计

1. 读取需求、项目指令、相关源码和已有改动，恢复任务状态。作者使用当前已配置模型，推荐 DeepSeek V4.1 Flash，不改 API/模型配置。
2. 保存需求和初稿，自动完成 design-review、逐项回应、修订和复审。design 阶段初审加复审最多 3 次。
3. 就绪后集中提交最终设计、差异、台账和证据，等待人工批准；中途不逐项询问，未收敛或审查者均不可用则集中报告 needs_attention。

## 实现

1. 确认用户已批准当前设计并授权实施。已有明确批准直接沿用；旧版本批准或模型 ready 不构成实施授权。
2. 按批准设计实现，运行必要测试和现有 gates，记录命令、退出码、结果及未执行项。
3. 自动执行 code-review、修复、测试与复审。code 阶段独立计数，初审加复审最多 3 次，不因修复或重调 Skill 重置。
4. 修复实质改变设计或业务范围时回到设计阶段，按已有授权处理批准；普通实现修复自动推进。
5. 就绪后集中提交最终变更、台账、复审及测试结果，等待人工批准代码。注明降级/同模型审查；上限未收敛如实报告，不自动提交、合并或部署。

## 连续性与权限

批准后继续当前任务，不另建清零任务；重启或压缩上下文后先读 state.json、最新候选和台账。

工具访问授权与业务审批分开。allowed-tools 仅预授权调用当轮所列工具，不覆盖 deny/组织策略，也不保证下次用户消息后继续生效。沿用本机权限设置预授权必要编辑、Codex、只读 Git/CodeGraph 和项目测试命令，不自行改权限或绕过限制。
