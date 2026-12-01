# 状态、台账与审批记录

初始化任务时读取 [state.template.json](state.template.json)、[findings.template.json](findings.template.json) 和 [approval.template.md](approval.template.md)，用原生 Read/Write 在任务目录填写真实内容，不提交带 `<...>` 占位符的记录。恢复已有任务时补缺失字段，不重新初始化或覆盖历史。本格式供模型与人工检查，不是审批执行器。

## state.json

`requirements_revision` 是冻结需求内容指纹；`stage` 是 design/code。每阶段初始 review_round=0，仅表示尚未发起审查；审查报告只能用 1—3。backend 初始 codex；访问失败后本阶段保持 claude-default，填写 fallback_reason。

发起审查**前**递增计数并保存一条 reviews 记录；报告返回后补结果。示例（第二轮 Codex 访问失败后，同轮兜底）：

```json
{
  "review_round": 2,
  "input_revision": "sha256:actual-content-digest",
  "attempts": [
    {"backend": "codex", "model": "gpt-6.1-sol", "outcome": "access_error", "evidence": "design/access-r2.md"},
    {"backend": "claude-default", "model": "unknown", "outcome": "report", "evidence": "design/review-r2.json"}
  ],
  "report": "design/review-r2.json",
  "verdict": "changes_requested"
}
```

发起前 attempts=[]、report=null、verdict=null；每次调用后追加真实记录。outcome 为 report/access_error/invalid_report/interrupted；invalid_report 不触发兜底，下次请求占下一轮。每轮最多一次 Codex；只有访问失败可以追加一次兜底。尚未返回的调用不能视为零成本重试；恢复时先查原任务，确认无有效报告则在剩余轮次内推进，不能补造已完成结果。

每阶段 approval 初始 null，只有明确人工批准才填写：

```json
{
  "requirements_revision": "sha256:actual-requirements-digest",
  "input_revision": "sha256:actually-approved-candidate-digest",
  "user_message": "批准当前第二版设计，按该方案实施",
  "evidence": "actual-conversation-reference-or-local-approval-note"
}
```

批准原话与来源须真实可定位，不能由模型猜测时间或发言。设计或代码内容变化时不沿用不匹配的批准；保留旧记录作为历史。

## findings.json

台账 items 是历轮问题的并集，保留 DR-/CR- 编号。每项沿用报告的 id、severity、status、location、evidence、impact、recommendation、verification，并补充 first_seen_round、last_reviewed_round、author_response、resolution；author_response 初始 null，resolution 初始 null。

作者回应记录 disposition（accepted/partially_accepted/rejected/pending）、rationale 和 change_evidence。resolved 只在审查者提供修复依据后设置；resolution 记录 review_round、input_revision、review_report、evidence。报告遗漏、重编号或作者声明不改变旧项状态；不能通过降低等级绕过开放 major/blocker。

## 恢复与提交审批前的一致性检查

1. task_id、阶段、需求指纹和实际候选一致；代码指纹覆盖基线与范围内 staged/unstaged/untracked 的当前内容。
2. review_round 是已持久化最高轮次，reviews 编号连续且不超过 3；统计历史调用，不因目录改名、修复、故障或压缩清零。下一轮之前检查是否还有额度。
3. 每份报告通过 review-schema.json 的结构约束，且 task_id/stage/轮次/input_revision 与该轮输入相符。退出码 0、旧文件存在不算新报告有效。
4. backend 与真实调用证据相符；降级后不再探测同阶段 Codex，实际模型未知填 unknown，同模型或未知模型不可宣称跨模型成功。
5. 台账并集完整；resolved 均有审查者绑定当前修订的证据。无开放 blocker/major、关键未知假设或业务待决项。
6. required 检查实际通过；gate result=incomplete、skipped、not_run 或执行失败不能算 passed。设计阶段不要求未来实现测试已执行。
7. 最终候选没有审查后的额外修改；否则用剩余额度复审，无额度则 needs_attention。
8. ready 只能产生 awaiting_approval。status=approved 必须存在匹配版本的真实人工批准；不满足前置条件时集中报告 needs_attention。
