# 人工审批材料：<task-id> / <design-or-code>

- 状态：awaiting_approval（材料就绪）或 needs_attention（未收敛）；此模板不是批准记录。
- 结论：跨模型审查通过 / 兜底审查通过 / 未通过或证据不足。
- 冻结需求版本：<requirements_revision>
- 当前候选：<path>；内容版本：<input_revision>；复核版本的命令与结果：<evidence>
- 最终报告：<review-rN.json>；本阶段轮次：<N>/3。
- 作者与各轮 reviewer/backend/model：<actual-or-unknown>。
- 降级原因、发生轮次、是否同模型独立上下文：<details-or-none>。

## 变更与问题闭环

链接最终候选、相对上一版差异、每轮 input/report/response 和 findings.json。
列出开放 blocker/major/minor、审查者确认的关闭依据、未接受意见及理由。

## 检查与证据

列出本阶段 required 检查、真实命令/退出码/结果/日志。skipped、not_run、执行失败和不适用分别说明。
列出证据缺口、未知假设、业务待决项与剩余风险；needs_attention 不得写成已通过。

## 人工决定

待用户明确批准当前需求及候选版本后，由主会话在 state.json 记录批准。
不预填批准时间或用户发言；旧版本批准、模型 ready 或退出码 0 均不替代批准。
代码批准不自动授权提交、合并或部署。
