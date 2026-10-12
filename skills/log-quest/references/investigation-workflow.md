# 调查工作流

## 概述

调查工作流分为 10 个阶段（A-J），从初始错误解析到最终报告生成。每个阶段都有明确的输入、输出和约束。

具体的查询构造、响应归一化、证据登记等由脚本实现，详见各模块文档。

## 阶段概览

| 阶段 | 目标 | 实现 |
|------|------|------|
| A | 解析初始错误 | `es_query.py` + `es_response.py` |
| B | 同业务流扩展 | `es_query.py` (flow) + `es_response.py` |
| C | 上下游追踪 | `es_query.py` (chain) + `es_response.py` |
| D | 业务键检索 | `es_query.py` (keys) + `mapping.py` |
| E | 定位 Trace 详情 | `es_query.py` (trace) + `parse_trace.py` |
| F | 建立假设 | 分析者判断（脚本不介入） |
| G | 数据库验证 | `db_plan.py` + `db_ingest.py` |
| H | 综合与分类 | 分析者判断（脚本不介入） |
| I | 报告生成 | `render.py` + `validate.py` |
| J | 最终审查 | `review.py` |

## 阶段 A：解析初始错误

### 目标
提取初始日志的关键字段，建立调查起点。

### 输入
- 初始错误日志 ID、ES `_id`，或 Kibana 查询条件
- 时间范围（默认以异常时间为中心 ±30 分钟）
- 环境/集群/服务范围

### 实现
1. 使用 `es_query.build_locate_query()` 构造查询
2. 通过 curl 发送查询到 ES
3. 使用 `es_response.normalize_es_response()` 归一化响应
4. 使用 `run_dir.allocate_evidence()` 登记证据

### 输出
- 标准化日志对象
- 初始证据（ev-log-001）
- 阶段状态：`completed` 或 `failed`

## 阶段 B：同业务流扩展

### 目标
根据 `correlation_id` 构建同一业务流的时间线。

### 实现
1. 使用 `es_query.build_flow_query()` 构造查询
2. 使用 `es_response.normalize_es_response()` 归一化响应
3. 使用 `es_response.build_timeline()` 构建时间线

### 约束
- 时间窗默认以异常时间为中心 ±30 分钟
- 结果数量上限：1000 条
- 查询超时限制：30 秒

### 输出
- 时间线（按时间排序的事件列表）
- 检索状态（completed/partial/failed/timeout）
- 日志列表

## 阶段 C：上下游追踪

### 目标
沿 `ref_id` 追踪上下游调用关系。

### 实现
1. 使用 `es_query.build_chain_query()` 构造查询
2. 使用 `es_response.normalize_es_response()` 归一化响应
3. 维护 visited 集合防止循环引用

### 约束
- 最大深度：5 层
- 最大日志数量：500 条
- 设置时间窗限制

### 输出
- 调用链图
- 关系列表
- 循环检测结果

## 阶段 D：业务键检索

### 目标
根据业务上下文中的键定位相关日志。

### 实现
1. 使用 `mapping.validate_business_key()` 验证业务键
2. 使用 `es_query.build_keys_query()` 构造查询
3. 使用 `es_response.normalize_es_response()` 归一化响应

### 约束
- 仅使用白名单字段路径（从 mapping 自动派生）
- 必须使用 keyword 类型
- 不得把任意用户字符串直接拼进查询表达式

### 输出
- 相关日志列表
- 匹配数量
- 截断状态

## 阶段 E：定位 Trace 详情

### 目标
获取异常请求的详细执行过程。

### 实现
1. 使用 `es_query.build_trace_query()` 构造查询
2. 使用 `es_response.normalize_es_response()` 归一化响应
3. 使用 `parse_trace.parse_content()` 解析 content 字段

### 约束
- trace 索引不支持 context.key 直接检索
- 避免在 trace 索引上进行全文搜索
- 使用 `ids` 查询批量获取 trace

### 输出
- 结构化的 trace 信息
- SQL 查询列表
- 异常堆栈

## 阶段 F：建立假设

### 目标
基于日志时间线形成可证伪的根因假设。

### 实现
此阶段由分析者判断，脚本不介入。但假设必须符合 `hypothesis.schema.json` 的结构：
- `hypothesis_id`（如 H-DATA-001）
- 可证伪的描述
- 支持证据列表
- 反证/缺失证据列表
- 状态：`proposed`、`testing`、`supported`、`rejected`、`inconclusive`

### 约束
- 优先调查能解释最多关键现象、且可用低风险查询验证的假设
- 禁止为了"找到根因"而只搜寻支持某个假设的证据

### 输出
- 假设列表

## 阶段 G：数据库验证

### 目标
当日志证据指向特定业务实体或数据关系时，通过只读查询验证数据层假设。

### 实现
1. 使用 `db_plan.plan_sql()` 或 `db_plan.plan_mongo_*()` 生成请求体
2. 通过 curl 发送请求到查询服务
3. 使用 `db_ingest.ingest_response()` 解析响应并登记证据

### 约束
- 仅执行只读查询
- 区分 `primary_datasource_id` 和 `datasource_id`
- `no_rows` 不等于"数据不存在"

### 输出
- 查询结果
- 证据列表
- 数据源状态

## 阶段 H：综合与分类

### 目标
综合日志和数据库证据，形成最终根因判断。

### 实现
此阶段由分析者判断，脚本不介入。但必须：
1. 按时间线建立事件顺序
2. 区分最早异常、直接错误、后续连锁异常
3. 选择证据支持程度最高的根因分类
4. 评估置信度

### 输出
- 根因分类
- 置信度
- 因果链
- 未解决问题

## 阶段 I：报告生成

### 目标
生成可离线查看的 HTML 报告，支持审阅与复核。

### 实现
1. 使用 `render.render_report()` 生成 HTML
2. 使用 `validate.validate_report()` 验证报告结构
3. 所有动态内容自动 HTML 转义

### 输出
- HTML 报告
- JSON 摘要

## 阶段 J：最终审查

### 目标
在报告交付前发现无证据结论、数据解释错误和安全问题。

### 实现
使用 `review.run_all_checks()` 执行 10 项机械检查：
1. 所有证据必须被引用
2. 所有引用的证据必须存在于索引中
3. no_rows 不能当作"数据不存在"
4. 失败状态不能当作成功证据
5. 部分/截断结果必须披露
6. primary_datasource_id 不能当作授权
7. 高置信度必须有反证
8. 不能泄露敏感字段
9. 不能提议写操作
10. 日志内容必须转义

### 输出
- 审查状态（`passed`、`passed_with_warnings`、`failed`）
- 问题列表

## 调查状态模型

### 整体调查状态
- `completed`：调查已结束，结论和限制已整理
- `partial`：调查已取得部分证据，但关键范围未完成
- `blocked`：权限或关键工具限制导致无法继续
- `failed`：调查流程发生无法恢复的错误

### 阶段状态
- `not_started`
- `running`
- `completed`
- `partial`
- `failed`
- `skipped`
- `not_authorized`
