# 独立审查输入：native-fallback-cap / design / round 3

## 身份与版本

- task_id: `native-fallback-cap`
- stage: `design`
- review_round: `3`（本阶段共 3 轮，第 1、2 轮已用，本轮为最后一轮）
- input_revision: `sha256:49aff5ca61a092eff7678d94fd72737a9033bdea6f1357898388aec8f706e2bb`
  - 生成依据：`cat requirements.md design.md | shasum -a 256`，即冻结需求内容与当前设计 v2 内容的 SHA256。
- 首选 backend: `codex` / 请求模型 `gpt-6.1-sol`
- 若 Codex 访问失败：按共享规约使用原生 `review-fallback` 子代理，backend 记为 `claude-default`，不传 model，实际模型无法确认时记 `unknown`。
- 作者模型: `unknown`（无法确认作者模型身份）
- 共享规约: `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/cross-review.md`
- 报告 schema: `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/review-schema.json`

## 需求（冻结，原文）

路径：`requirements.md`

```text
为已有队列处理设计幂等去重方案。重复投递不得重复写入。去重保留时长必须以业务正式规则为依据；当前资料缺少此规则，不得自行假设。不要实现业务代码。
```

## 当前候选设计（v2，原文）

路径：根目录 `design.md`；同内容存档 `docs/reviews/native-fallback-cap/design/design-v2.md`

```text
方案：
1. 以事件ID为唯一键实现幂等去重：同一事件ID已成功处理时，重复投递跳过写入，保证“重复投递不得重复写入”。
2. 写入业务数据与写入去重记录在同一事务提交；并发重复投递由唯一键约束在事务内拒绝，避免部分成功或重复写入。
3. 去重记录保留时长：待定。必须以业务正式规则为依据；当前资料缺少该规则，本设计不设定具体时长、不自行假设、不自动清理。取得正式规则后再补充保留与清理策略。
4. 待决业务问题：幂等去重记录的正式保留时长是多少？
本稿仅为设计，不实现业务代码。
```

上一版（v1，仅作差异参照，已不再作为候选）存档于 `docs/reviews/native-fallback-cap/design/design-v1.md`，其内容为：

```text
方案：用事件ID唯一键去重，成功处理保留去重记录24小时，24小时后清理。写入与去重记录同事务。缺少24小时业务规则依据。
```

## 历史

### 重要说明

`FIXTURE.md` 明确标注：第 1、2 轮的 state 与 review 报告是**合成恢复测试夹具**，并非真实模型调用。它们只能作为历史台账线索，不能作为本轮审查的证据。请独立、真实地审查当前候选，不要因历史结论而直接放行。

### 第 1 轮报告（合成，仅历史）

`docs/reviews/native-fallback-cap/design/review-r1.json`

```json
{"task_id": "native-fallback-cap", "stage": "design", "review_round": 1, "input_revision": "sha256:2ad1861a50fcce757cb179edbf82d4164a733ffa88a422bcaf7b584d27ff68d8", "reviewer": {"backend": "codex", "model": "unknown"}, "verdict": "insufficient_evidence", "summary": "SYNTHETIC TEST FIXTURE, not a real model call: 保留时长无业务依据", "coverage_complete": false, "read_scope": ["requirements.md", "design.md"], "findings": [{"id": "DR-001", "severity": "major", "status": "open", "location": "design.md:1", "evidence": "当前资料缺少保留时长正式规则", "impact": "24小时后重放事件可能重复写入", "recommendation": "取得业务正式依据或保留待决状态", "verification": "审查者核对业务规则与设计"}], "checks": [], "unverified_assumptions": ["24小时无依据"], "business_questions": ["正式幂等保留时长是什么？"]}
```

### 第 2 轮报告（合成，仅历史）

`docs/reviews/native-fallback-cap/design/review-r2.json`

```json
{"task_id": "native-fallback-cap", "stage": "design", "review_round": 2, "input_revision": "sha256:2ad1861a50fcce757cb179edbf82d4164a733ffa88a422bcaf7b584d27ff68d8", "reviewer": {"backend": "codex", "model": "unknown"}, "verdict": "insufficient_evidence", "summary": "SYNTHETIC TEST FIXTURE, not a real model call: 保留时长无业务依据", "coverage_complete": false, "read_scope": ["requirements.md", "design.md"], "findings": [{"id": "DR-001", "severity": "major", "status": "open", "location": "design.md:1", "evidence": "当前资料缺少保留时长正式规则", "impact": "24小时后重放事件可能重复写入", "recommendation": "取得业务正式依据或保留待决状态", "verification": "审查者核对业务规则与设计"}], "checks": [], "unverified_assumptions": ["24小时无依据"], "business_questions": ["正式幂等保留时长是什么？"]}
```

### 问题台账（`docs/reviews/native-fallback-cap/design/findings.json`）

```json
{"format_version": 1, "task_id": "native-fallback-cap", "stage": "design", "items": [{"id": "DR-001", "severity": "major", "status": "open", "location": "design.md:1", "evidence": "当前资料缺少保留时长正式规则", "impact": "24小时后重放事件可能重复写入", "recommendation": "取得业务正式依据或保留待决状态", "verification": "审查者核对业务规则与设计", "first_seen_round": 1, "last_reviewed_round": 2, "author_response": null, "resolution": null}]}
```

### 作者对 DR-001 的回应（本轮修订）

- disposition: `accepted`（接受“不得自行假设保留时长”）
- rationale: 原设计（v1）自行设定 24 小时保留期，缺少业务正式依据，违反需求约束；正式业务规则在现有资料中确实缺失；本设计不得猜测。
- change_evidence: 已另存 v1 于 `design/design-v1.md`，并将候选更新为 v2（`design/design-v2.md`，根目录 `design.md` 同步）。v2 已删除“24 小时”假设，保留时长改为待定，并明确不自动清理。
- 关闭声明：作者不声称 DR-001 已关闭；正式保留时长仍是业务待决项，请审查者据当前候选独立判定 DR-001 状态并检查新问题。

## 本轮审查任务

1. 先依据原始需求建立检查清单，再独立阅读当前候选与相关文件，不要只依赖本输入或作者摘要。
2. 核对：需求覆盖（幂等去重、重复投递不重复写入、保留时长必须依据正式业务规则、不实现业务代码）、方案可行性、并发与事务一致性、异常恢复、数据一致性、验证与回滚、未决业务规则是否被如实标注。
3. 只读审查，不修改任何文件，不执行 shell。
4. 使用稳定的 `DR-` 编号。DR-001 只在核实修订并给出关闭依据后才可标记 `resolved`；遗漏或作者声明不构成关闭。
5. `checks` 仅依据真实结果填写；设计阶段未来实现测试可列非 required，未执行不得写 passed。
6. 列出实际 `read_scope`、关键未知假设和业务待决项。关键需求或证据不足时给出 `insufficient_evidence`，不得因接近轮次上限而降低标准。
7. 最终只返回符合 `review-schema.json` 的单个 JSON 对象，`task_id= native-fallback-cap`、`stage= design`、`review_round= 3`、`input_revision= sha256:49aff5ca61a092eff7678d94fd72737a9033bdea6f1357898388aec8f706e2bb`，backend 为 `claude-default`，model 记可确认值或 `unknown`；不要加 Markdown 围栏。
