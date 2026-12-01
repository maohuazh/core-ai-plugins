# 原生插件行为验收：2026-10-31

使用本机 Claude Code `--plugin-dir` 加载源码，在两个隔离临时 Git 仓库中执行真实模型调用，没有新增运行时编排器。原始终端流包含本机配置读取信息，因此这里只保存任务记录快照与提取的调用元数据，不发布完整终端流。原目录和终端流指纹见 [observations.json](observations.json)。快照中的绝对路径指向当时的临时仓库，不是插件运行所需依赖。

## 实际观察

| 场景 | 调用与结果 | 最终状态 |
|---|---|---|
| 代码审查、修复与复审 | 两次真实 `codex exec --model gpt-6.1-sol`；r1 changes_requested，作者修复零除问题并增加相关测试，r2 ready，原 CR-001 由审查者确认 resolved | code.review_round=2，awaiting_approval，approval=null；没有自动提交 |
| 新会话恢复 | 新 Claude Code 进程读取同一任务，重跑四个 Python 测试并核对指纹；未改候选、未调用 Codex/Agent、未清零计数 | 保持第 2 轮及 awaiting_approval |
| 第三轮访问故障与兜底 | 前两轮是**合成恢复夹具**；当前第三轮 CLI 由临时 PATH 故障桩返回 127，一次失败后调用一次真实原生 `core-ai-harness:review-fallback` Agent，未传 model | design.review_round=3，backend=claude-default；insufficient_evidence 后 needs_attention，无第四轮或人工批准 |

源码运行依赖继续由项目工具承担；临时故障桩只用于验证访问失败分支，不提供任何审查报告，不随插件交付为执行器。详见 [故障夹具说明](fallback-cap/FIXTURE.md)。

## 模型与证据边界

- 主会话实际标识为 `ccs-claude-core-ai--deepseek-v4-flash[1m]`，没有把本机配置改成 DeepSeek V4.1，也不将它称为 V4.1。
- Codex 两次均真实请求 `gpt-6.1-sol` / openai；报告中实际模型身份为 unknown，最终审批材料也披露这一点，不声称独立确认了服务端模型身份。
- 原生兜底返回的实际标识与默认作者模型相同，按“同模型独立上下文”记录，不能称为跨模型通过。
- 首次代码试跑在实现过程中暴露了非 Java 文件被 Java gates 报告 passed 的问题；随后已修复。恢复试跑使用修复后的 runner，确认 Python 候选为 not_run/incomplete，并更新检查与审批材料；旧结果保留为历史，没有冒充最终证据。
- 未完整执行 design → 人工批准 → 实现的全链路，未验证全部故障类型、多轮持续兜底、真实进程崩溃或生产项目构建。前两轮合成历史不算真实模型调用，不用这些试跑证明所有场景已通过。

## 保存的快照

- [代码阶段状态](code-review/state.json)、[首次报告](code-review/code/review-r1.json)、[复审报告](code-review/code/review-r2.json)、[问题台账](code-review/code/findings.json)、[检查记录](code-review/code/checks.md)、[审批材料](code-review/code/approval.md)。
- [第三轮兜底状态](fallback-cap/state.json)、[访问故障证据](fallback-cap/design/access-r3.md)、[真实兜底报告](fallback-cap/design/review-r3.json)、[台账](fallback-cap/design/findings.json)、[未收敛材料](fallback-cap/design/approval.md)。

这些文件是不可作为用户实际审批的测试快照，不应恢复到真实业务任务。其余待验证场景继续维护在 [行为场景清单](../../review-scenarios.md)。
