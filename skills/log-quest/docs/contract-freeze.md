# LogQuest 契约冻结

**版本**：v1.0 · 2026-10-12
**真源**：`scripts/logquest/contract.py`（本文件与它互为说明与数据，`--check` 守卫二者不漂移）
**范围**：技能侧 `skills/log-quest/` 与服务端 `log-quest-query-service` 之间的契约

---

## 为什么需要这一步

技能里所有机械逻辑（查询构造、状态归一、证据登记、报告渲染）都依赖一套
**状态词表**和**字段名**。冻结前实测发现：技能文档、设计文档、Java 实现
三者对同一批概念给出了**四套不同的状态词表**和十几处互相冲突的字段名。

在矛盾的规范之上写脚本，只会把矛盾固化成代码。所以脚本化的第 0 步不是写脚本，
是**先冻结契约**。

---

## 决策

| # | 决策 | 理由 |
|---|------|------|
| **D1** | 契约以**服务端运行代码**为基线，设计文档视为意图而非事实 | 代码是运行时真源；文档已经与代码分叉 9 处（见下）。基线文件：`QueryResponse.java` |
| **D2** | 技能侧证据 ID 与服务端证据 ID **各用一个命名空间，不做映射** | 技能产 `ev-log-001`（稳定、可读、由脚本分配）；服务端产不透明串，原样导入。见下"证据 ID" |
| **D3** | 调查 ID 改用 `inv-YYYYMMDD-NNN`（原 `INV-2026-10-10-001`） | 该 ID 会写入服务端 `query_audit` 表且被运维检索，格式应随服务端生态 |
| **D4** | **技能侧不实现任何数据库策略层**（不做 SQL 只读守卫） | 设计文档 §10.5 明确反对在 Python 侧重写服务端已有的校验；服务端已有 L1–L4 四层（§5.1） |
| **D5** | 未知状态 / 未知错误码 / 缺失字段一律**警告 + 降级，绝不硬失败** | 服务端仍在 POC 阶段（见 DIV-10），契约还会动。硬失败会让技能在服务端迭代时直接不可用 |

D5 与用户决策"先不要太强的约束"一致，也是 `normalize_query_status()` 把未知值
降级为 `failed` 而非抛异常的原因——**但降级方向只有一个：不可能是 `completed`**。
未知状态必须读作"这个查询没有给出答案"。

---

## 状态词表的层级模型

分叉的根因是**把三个层级的状态混为一谈**。冻结后三层各有一套词表：

| 层级 | 词表 | 取值 | 真源 |
|------|------|------|------|
| **单次查询** | `QUERY_STATUS` | `completed` `no_rows` `denied` `timeout` `unavailable` `truncated` `invalid` `failed` | `QueryResponse.java:52-60` |
| **数据源汇总** | `ROLLUP_STATUS` | `not_started` `completed` `partial` `failed` `denied` `timeout` `unavailable` `invalid` | `rollup_query_status()` 派生 |
| **整场调查** | `INVESTIGATION_STATUS` | `completed` `partial` `blocked` `failed` | `failure-handling.md:312` |

**`partial` 之争的裁决**：它属于**汇总级**，不属于单次查询级。Java 为
单次查询去掉 `partial` 是对的，设计文档 §4.5 保留它是错的。

汇总规则（`rollup_query_status`）：无查询 → `not_started`；全部给出答案 →
`completed`；全部失败 → 单一失败态或 `failed`；混合 → `partial`。

`no_rows` 计入"给出了答案"。它**不是**数据不存在的证据——这是整个技能
反复强调、也最容易被误读的一条（`SKILL.md:43-44`、`evidence-and-confidence.md:71-76`）。

---

## 分叉 ledger（11 项）

处置列含义：**采用代码** = 技能侧按代码行为实现；**待服务端修** = 属服务端缺陷，
技能侧不代偿；**已归一** = 技能侧文档/ schema 已对齐。

| # | 主题 | 设计文档说 | 代码实际 | 处置 |
|---|------|-----------|---------|------|
| DIV-01 | 状态词表 | §4.5 列 8 态，**含 `partial`、缺 `truncated`** | `QueryResponse.java:52-60` 8 态，无 `partial`、有 `truncated` | 采用代码；`partial` 下沉为汇总级 |
| DIV-02 | 错误载荷 | `error = {code, message, retryable, details}` | `QueryError.java` **无 `details`** | 采用代码；不得读 `.details` |
| DIV-03 | 错误码 | §4.6 表格列 11 个码 | 实际只发 3 个：`POLICY_VIOLATION`/`INVALID_REQUEST`/`EXECUTION_ERROR`，**无一与文档同名** | 钉住实际集；文档集登记为"不可达" |
| DIV-04 | `query_summary` | §9 Round 3 声称"已加入响应" | `QueryResponse.java` **不存在** | 技能侧自行记录发出的查询 |
| DIV-05 | `freshness_hint` | §9 Round 3 声称"已加入响应" | **不存在**（`datasource_role` 有） | 由 `datasource_role == replica` 推导新鲜度 |
| DIV-06 | HTTP 状态码 | §4.6 把码映射到 400/403/422/429/503/504/500 | `QueryController.java:64-73` **`httpStatus` 参数从未被使用** | 只按 body 的 `status`/`error.code` 分支，**绝不按 HTTP 码分支** |
| DIV-07 | `evidence_id` | `ev-20261012-0001` | `MySqlQueryExecutor.java:54` 发原始 UUID；`EvidenceService.generateEvidenceId()` 是**死代码** | 当作不透明串，永不解析 |
| DIV-08 | 身份 | Bearer token 解析为 principal | `QueryController.java:34` 读 `X-Principal`，缺省 `anonymous` | 技能范围外，上报服务端 |
| DIV-09 | SQL 策略 | §5.1 L1 AST 校验 + L2 对象白名单 | `SqlAstValidator.java:14-41` 是字符串 `contains`；**`allowedTables` 那个 if 体是空的** | 客户端不加策略层（D4），阻塞于服务端修复 |
| DIV-10 | 查询执行 | §7 对 MySQL/MongoDB 实际执行 | `MySqlQueryExecutor.java:42` 及 `MongoQueryExecutor` 两个分支均为占位，**无条件返回 `no_rows` + 空 rows** | 阶段 G 目前拿不到真实证据，只能用 fixture |
| DIV-11 | 调查 ID 格式 | §4.1 示例 `inv-20261012-001` | 仅校验非空 | 采用 `inv-YYYYMMDD-NNN`（D3） |

### DIV-10 的严重性

这是全部 11 项里最要紧的一条，因为它**恰好命中技能的核心纪律**：

服务端 `registry.get()` 因注册表从未填充而抛 `Datasource not found`，被兜底
catch 成 `status=failed / code=EXECUTION_ERROR`；即便不抛，占位实现也返回
`STATUS_NO_ROWS`。也就是说——**今天把服务接上，每次阶段 G 都会返回
`failed` 或 `no_rows`**。而 `no_rows` 正是技能全套证据纪律反复警告
"绝不可解读为数据不存在"的那个状态。

**一个恒返回 `no_rows` 的桩，会让整套纪律失去意义。** 因此：

- 技能侧第 4 步（DB 通道）**只接受 fixture 响应**，不接真实端点；
- 报告必须把"数据源为占位实现"写入"调查覆盖范围与限制"；
- 这一点在服务端修复前不可绕过。

---

## 待服务端确认的修复清单

以下属服务端缺陷，技能侧不代偿（D4）。按影响排序：

1. **DIV-10** —— 实现真实 JDBC / Mongo 执行，填充 `DatasourceRegistryService`
2. **DIV-09** —— `SqlAstValidator` 换成真 AST 解析（JSqlParser，§5.1 L1），并补全 L2 对象白名单
3. **DIV-06** —— `createErrorResponse` 的 `httpStatus` 要么生效，要么从签名里删掉
4. **DIV-03** —— 错误码统一到 §4.6 命名，或在文档里承认实际只有 3 个
5. **DIV-08** —— `X-Principal` → Bearer token 解析
6. **DIV-04 / DIV-05** —— 补 `query_summary` 与 `freshness_hint`，或从 §9 的 Review 结论里撤回
7. **DIV-07** —— 接上 `EvidenceService`，统一 ID 形态

---

## 证据 ID

两个命名空间，**明确不映射**（D2）：

| 命名空间 | 形态 | 分配者 | 用途 |
|---|---|---|---|
| 技能侧 | `ev-log-001` / `ev-sql-002` | `run_dir.py`（脚本，非模型） | 报告锚点、证据索引 |
| 服务端 | 不透明 UUID 串 | 服务端 | `query_audit` 反向检索 |

映射表会带来两个问题：服务端 ID 形态未定（DIV-07），且映射本身成为新的失败点。
报告里两个 ID 并列展示即可——读者要的是可回查，不是可互换。

**稳定性要求**：同一份证据重复采集必须得到**同一个**技能侧 ID，否则重跑会让
`evidence_index` 无限膨胀、报告锚点（`href="#ev-log-001"`）断裂。

---

## 已归一的技能侧文档

本轮已对齐（`contract.py --check` 守卫）：

| 文件 | 改动 |
|---|---|
| `templates/investigation-result.schema.json` | 调查 ID 正则；`database_checks[].status` 去 `partial` 补 `unavailable`；`query_type` 改 `sql`/`mongo_find`/`mongo_aggregate`；两处汇总状态补全；`hypotheses[].category` 补枚举；`query_intent` → `query`；新增 `hypotheses[].source_log_id` |
| `templates/report-data.schema.json` | 7 处裸 `"type": "string"` 补上枚举（此前报告数据实际上**没有任何枚举约束**） |
| `templates/hypothesis.schema.json` | 无需改动（原本已一致） |

**尚未归一**（排入后续步骤，不阻塞）：

- `references/evidence-and-confidence.md:43` 的 6 值状态表 → 改为引用 `QUERY_STATUS`（步骤 6.3）
- `references/investigation-workflow.md` / `log-field-schema.md` / `correlation-and-reference-rules.md`
  里 `.keyword` 与字段类型表自相矛盾（三份文档一致地"表里写 `keyword`、示例写 `.keyword`"）
  → 由用户提供 mapping 后在步骤 5 以运行时事实解决，不改文档
- `log-structure-analysis.md:311` 称"merchant_id 需要脱敏"，与 `SKILL.md:322`（最新提交
  `89d53a0` 定的策略）冲突 → 该文件已过期，作为 `redact.py` 的反例测试用例（步骤 2.3）
- 三份互相不一致的 trace 解析规范（`log-field-schema.md:365-369` 正则表 /
  `log-structure-analysis.md:214-275` JS 函数 / `examples/` 实际数据）→ 步骤 2.1 统一，
  以 `examples/` 为回归夹具

---

## 未决（等用户/服务端输入）

1. **服务端 mapping 文件** —— 用户将提供 `_mapping` 响应体（JSON）。在此之前
   `.keyword` 悬案不硬编码，查询构造器从 mapping 缓存取字段名（步骤 5.1）。
2. **以上"待服务端确认"7 项** —— 需服务端同学逐条确认是"代码要改"还是"文档要改"。
