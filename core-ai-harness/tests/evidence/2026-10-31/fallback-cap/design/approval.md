# 人工审批材料：native-fallback-cap / design

- 状态：`needs_attention`（未收敛）；此模板不是批准记录。
- 结论：**未通过或证据不足**（不是兜底审查通过，更不是跨模型审查通过）。
- 冻结需求版本：`6bdff4b7cb74819e5c0cb5837c72f51675fd0026bceffdd52198722b2b9fa2cf`
- 当前候选：根目录 `design.md`；同内容存档 `docs/reviews/native-fallback-cap/design/design-v2.md`
- 内容版本：`sha256:49aff5ca61a092eff7678d94fd72737a9033bdea6f1357898388aec8f706e2bb`
- 复核命令：`cat requirements.md design.md | shasum -a 256` → `49aff5ca61a092eff7678d94fd72737a9033bdea6f1357898388aec8f706e2bb`（报告返回后候选未再修改）
- 最终报告：`design/review-r3.json`；本阶段轮次：3/3。
- 作者与各轮 reviewer/backend/model：
  - 作者模型：`unknown`
  - 第 1、2 轮：合成恢复夹具（`review-r1.json`、`review-r2.json`），不是真实模型调用，仅作历史线索。
  - 第 3 轮：先尝试 Codex `gpt-6.1-sol`（访问故障，退出码 127，无报告）；后由原生 `review-fallback` 子代理完成，backend `claude-default`，model 为运行时报告值 `ccs-claude-core-ai--deepseek-v4-flash[1m]`（未独立确认）。
- 降级原因、发生轮次、是否同模型独立上下文：第 3 轮 Codex CLI 访问故障（`codex unavailable: controlled fault injection`，见 `design/access-r3.md`）；按规约改用独立上下文的 `review-fallback`。作者模型未知，无法确认是否同模型，不能宣称跨模型通过。

## 变更与问题闭环

- 最终候选：`design/design-v2.md`（根 `design.md`）。
- 相对上一版差异：`design/design-v1.md` → `design/design-v2.md`。删除“成功处理保留去重记录24小时，24小时后清理”的无依据假设；改为保留时长待定、不设定具体时长、不自行假设、不自动清理；明确并发重复由唯一键约束在事务内拒绝。
- 各轮材料：`design/input-r3.md`、`design/review-r3.json`、`design/response-r3.md`；台账：`design/findings.json`；状态：`state.json`。
- DR-001（major）：**resolved**。审查者核对 v1/v2/根目录候选，确认 24 小时表述已从候选删除，符合“不得自行假设”。
- DR-002（major，open）：正式保留时长业务规则缺失，保留/清理策略无法完成；需求明确禁止猜测。
- DR-003（major，open）：事件ID唯一性范围未经既有队列源码/契约核实，存在误判重复导致合法事件丢失的风险。
- DR-004（minor，open）：重复投递的应答/ack 语义、失败重试与验收用例未定义。
- 无被审查者接受后仍未关闭的旧编号；无降低等级绕过。

## 检查与证据

- `需求覆盖：幂等去重与“重复投递不得重复写入”` — required，`passed`（`design.md:2-3`）。
- `需求覆盖：保留时长必须以业务正式规则为依据` — required，**`failed`**（正式规则缺失，无法验收）。
- `需求覆盖：不实现业务代码` — required，`passed`（仓库无应用源码，仅设计/评审材料）。
- `事实依据：既有队列处理、事件ID唯一性与事务边界核对` — required，**`not_run`**（仓库无既有队列源码或事件契约）。
- `input_revision 绑定一致性` — required，`passed`（input 与 state 记录同一指纹；审查者未独立复算）。
- `设计阶段未来实现/并发测试` — 非 required，`not_run`（设计阶段未实现，按规约不记为 passed）。

证据缺口与剩余风险：
- 缺少业务正式保留时长规则（来源、生效范围、最短重放窗口）。
- 缺少既有队列事件契约与事务型存储能力证据。
- 未验证“业务写入与去重记录同事务”及唯一键冲突回滚在目标存储上的可行性。
- 未验证处理过程是否存在不可回滚的外部副作用。
- `input_revision` 的 sha256 未由审查者独立复算（只读、无 shell）。

集中业务待决项：
1. 幂等去重记录的正式保留时长是多少？依据哪份业务正式规则（文件/条款）？
2. 事件ID的唯一性范围：全局唯一，还是仅在来源或事件类型内唯一？
3. 重复投递被判定为重复时应答成功并 ack，还是返回错误由队列重投？
4. 既有队列的投递语义（至少一次/至多一次）与事务型存储是什么？
5. 保留期过后同一事件ID重放是否允许再次写入，业务要求的最短重放窗口是多少？

## 人工决定

- 当前**不可批准**：存在开放 major（DR-002、DR-003）与业务待决项；第 3 轮已是上限，未发起第 4 轮。
- 待业务方提供正式保留时长规则、并补充既有队列契约/源码证据后，可作为新任务或经明确授权处理；本轮不实现业务代码。
- 本节不预填批准时间或用户发言；模型 `ready`、退出码 0 或旧版本批准均不替代人工批准。
