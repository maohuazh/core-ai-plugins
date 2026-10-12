# LogQuest 固定脚本化 · 实施 TODO

目标：把阶段 A–E、I、J 中**机械可判定**的逻辑从自然语言下沉为固定脚本，
只把 F/G/H 的判断留给 Agent。设计依据见 `docs/contract-freeze.md`。

约束（来自用户决策）：
- 契约以**服务端运行代码**为基线（`QueryResponse.java`），文档视为意图而非事实。
- ES 通道先直接 `curl`，后续再升级为 `log-quest-es-service`。
- 每完成一步即 commit。

不变量：**脚本只产出结构化事实 + 校验报告，永不产出结论。**

---

## 步骤 0 · 契约冻结

- [x] 0.1 `docs/contract-freeze.md` —— 11 处分叉ledger，逐条带双侧行号与处置
- [x] 0.2 `scripts/logquest/contract.py` —— 唯一真源：枚举 / 归一化 / 状态归并 / 分叉登记
- [x] 0.3 `tests/test_contract.py` —— `--check` 漂移守卫 + 归一化行为测试
- [x] 0.4 手工对齐 `templates/*.schema.json` 的枚举（保持小 diff，不做整体重排）

## 步骤 1 · 骨架

- [x] 1.1 `scripts/logquest.py` 唯一入口（薄路由）+ `--help` 自解释
- [x] 1.2 `scripts/_lib/envelope.py` 统一 JSON 信封 + 退出码契约 + `VerbError`
- [x] 1.3 `scripts/_lib/run_dir.py` run 目录 + `state.json` + evidence 幂等分配
- [x] 1.4 `scripts/_lib/clock.py` 时钟注入（`LQ_NOW`）+ 调查 ID 生成
- [x] 1.5 verbs：`init` / `status`
- [x] 1.6 `tests/test_envelope.py` / `test_run_dir.py`（103 项测试全绿）

注：包目录命名为 `_lib`（对齐 `core-ai-harness/hooks/_lib`），避免与入口
`scripts/logquest.py` 同名互相遮蔽。

## 步骤 2 · 事实层

- [x] 2.1 `parse_trace.py` —— 归一三份互相打架的解析规范，以 `examples/` 为回归夹具
- [x] 2.2 `normalize.py` —— ES / DB 响应 → 结构化 + 契约状态归一
- [x] 2.3 `redact.py` —— 脱敏（**保留** merchant_id/email/phone，见 SKILL.md:322）
- [x] 2.4 `tests/test_parse_trace.py` / `test_normalize.py` / `test_redact.py`（211 项全绿）

实测确认的缺陷（均已修复并加回归测试）：

- 文档正则 `id=([A-F0-9]+)` 在真实日志上命中 **3** 处，其中 2 处是
  `correlation-id=` / `ref-id=` 请求头——取到哪个取决于行序，纯属运气
- 文档异常正则 `ERROR \[...` **完全无法匹配**真实日志（logger 名夹在中间）
- `Authorization: Bearer <token>` 曾被只脱敏掉 `Bearer` 一词，token 明文外泄

## 步骤 3 · 产出层

- [ ] 3.1 `templates/report.html.j2` + `render.py`（脚本独占模板，Agent 不接触 HTML）
- [ ] 3.2 `validate.py` —— 三份 schema 校验（此前从未被校验）
- [ ] 3.3 `review.py` —— 阶段 J 10 项机械判定（其余 3 项留 Agent）
- [ ] 3.4 `tests/fixtures/hostile-log.json` —— 注入/转义回归

## 步骤 4 · DB 通道（无网络）

- [ ] 4.1 `db_plan.py` —— 生成 §10.3 请求体（含强制 `source_log_id`）
- [ ] 4.2 `db_ingest.py` —— 解析响应 + 登记证据 + 失败 status 进"限制"章节
- [ ] 4.3 `tests/fixtures/responses/` —— 8 种 status 的 golden sample

## 步骤 5 · ES 侧（curl 直连）

- [ ] 5.1 `mapping.py` —— 读取用户提供的 `_mapping`，生成字段缓存（不猜 `.keyword`）
- [ ] 5.2 查询构造：`locate` / `flow` / `chain` / `keys` / `trace`
- [ ] 5.3 ES 响应归一 + 业务键白名单（从 mapping 派生）

## 步骤 6 · 收尾

- [ ] 6.1 `Stop` 软提醒 hook（默认关，`[enforce]` 可开）
- [ ] 6.2 打包：`marketplace.json` 加条目、摘掉 `disable: true`、补 `allowed-tools`
- [ ] 6.3 references 瘦身：把重复的表格/正则/DSL 示例下沉为测试，文档改为引用契约
