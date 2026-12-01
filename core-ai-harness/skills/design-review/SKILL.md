---
name: design-review
description: "技术方案交叉审查，首选 Codex GPT-6.1 Sol，不可访问时用默认模型独立兜底，支持授权后的修订复审。"
allowed-tools: Read, Glob, Grep, Bash(codex exec *)
---

# Design Review

插件根目录：`${CLAUDE_PLUGIN_ROOT}`。

开始前读取 [共享规约](../../references/cross-review.md)，按 [输入模板](../../references/review-prompt.md) 准备本轮资料，报告用 [JSON 契约](../../references/review-schema.json)。

同时读取 [实现与数据流规范](../../rules/implementation-discipline.md)；FBR/core-ng 项目再读 [Java 边界规范](../../rules/fbr-java-boundaries.md)。检查兼容/存储选择的事实依据、目标部署、对象转换职责、输入所有权及接口模块独立性；不能把这次会话的临时方案推广为全局要求。

```text
/core-ai-harness:design-review <设计稿路径> [--fix]
```

本次请求：$ARGUMENTS

1. 明确设计、原始需求和任务范围；恢复已有状态、批准记录及 design.review_round。仅 review 时只读报告，明确授权修订或 --fix 后才修改复审。
2. 核对需求映射、源码依据、方案取舍、数据/接口、权限兼容、并发幂等、异常恢复、实施、验收和回滚。遵守项目 CodeGraph 指令与既有约束。
3. 冻结候选，生成 input-rN.md，按共享规约真实调用 Codex / gpt-6.1-sol，不用同模型角色冒充 Codex。
4. 访问故障才用原生 review-fallback 补成本次审查，不传 model；本阶段后续保持兜底。正常负面意见不触发降级。
5. 更新 DR- 台账；有修改授权时逐项回应、另存版本并复审。初审加复审合计最多 3 次，修订与兜底不清零。无修改授权则提交本次报告。
6. 满足条件后生成 design/approval.md，停在 awaiting_approval；保留跨模型/兜底、真实模型和未验证项。上限仍有问题则 needs_attention，设计批准前不实现业务代码。
