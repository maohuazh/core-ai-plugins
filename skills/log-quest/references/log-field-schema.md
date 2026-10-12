# 日志字段定义

## 概述

定义 LogQuest 处理的日志字段结构，包括 Action 索引和 Trace 索引的字段定义。

## Action 索引字段

### 核心字段

| 字段名 | 类型 | 说明 | 示例 |
|--------|------|------|------|
| `@timestamp` | date | 时间戳 | `2026-10-10T11:17:18.704896811Z` |
| `id` | keyword | 请求 ID（主键） | `A1258818F02B8859C9E8` |
| `app` | keyword | 服务名 | `report-service` |
| `host` | keyword | 主机名 | `report-service-66555d7449-x5t9b` |
| `result` | keyword | 执行结果 | `ERROR` / `SUCCESS` |
| `ref_id` | keyword[] | 上游请求引用 ID | `["A1258818EADBFBE7C5BC"]` |
| `correlation_id` | keyword[] | 业务流关联 ID | `["A1258818EADBFBE7C5BC"]` |
| `client` | keyword[] | 客户端标识 | `["merchant-site"]` |
| `action` | keyword | 操作路径 | `api:put:/bo/report/ads/campaign/summary` |
| `error_code` | keyword | 错误码 | `core.framework.db.UncheckedSQLException` |
| `error_message` | text | 错误消息 | `Unknown column 'channel' in 'where clause'` |
| `elapsed` | long | 耗时（纳秒） | `5745546` |

### context 字段

| 字段名 | 类型 | 说明 | 示例 |
|--------|------|------|------|
| `context.controller` | keyword[] | 控制器类名 | `["app.report.web.BOReportWebServiceImpl.getAdsCampaignSummary"]` |
| `context.response_code` | keyword[] | HTTP 响应码 | `["500"]` |
| `context.method` | keyword[] | HTTP 方法 | `["PUT"]` |
| `context.client_ip` | keyword[] | 客户端 IP | `["10.0.66.110"]` |
| `context.merchant_id` | keyword[] | 商户 ID（业务键） | `["d5673e51-9e7b-4e64-957d-767b67df8db7"]` |
| `context.path_pattern` | keyword[] | 路径模式 | `["/bo/report/ads/campaign/summary"]` |
| `context.request_url` | keyword[] | 请求 URL | `["https://report-service/bo/report/ads/campaign/summary"]` |

### 性能字段

| 字段名 | 类型 | 说明 | 示例 |
|--------|------|------|------|
| `stats.db_queries` | integer | 数据库查询次数 | `1` |
| `stats.http_delay` | long | HTTP 延迟（纳秒） | `182893` |
| `perf_stats.db.total_elapsed` | long | 数据库总耗时（纳秒） | `4309781` |
| `perf_stats.db.count` | integer | 数据库调用次数 | `1` |

## Trace 索引字段

### 核心字段

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `@timestamp` | date | 时间戳 |
| `_id` | keyword | 文档 ID（等于 action 的 id） |
| `app` | keyword | 服务名 |
| `result` | keyword | 执行结果 |
| `action` | keyword | 操作路径 |
| `error_code` | keyword | 错误码 |
| `content` | text | 完整的执行日志（非结构化） |

### content 字段结构

`content` 字段包含完整的执行日志，按时间顺序排列：

1. HTTP 请求开始标记：`=== http begin ===`
2. 请求 ID：`id=<request_id>`
3. 时间戳：`date=<timestamp>`
4. 线程信息：`thread=<thread_name>`
5. HTTP 延迟：`httpDelay=<delay_ns>`
6. 请求信息：`[request] method=<method>, requestURL=<url>`
7. 请求头：`[request:header] <name>=<value>`
8. 请求体：`[request] body=<json>`
9. 路由信息：`pathPattern=<pattern>`, `action=<action>`, `controller=<controller>`
10. 上下文信息：`[context] <key>=<value>`
11. SQL 查询：`selectOne, sql=<sql>, params=[<params>], returnedRows=<rows>, elapsed=<ns>`
12. 异常信息：`ERROR [<exception_type>] <message>, sqlState=<state>, errorCode=<code>`
13. 响应信息：`[response] statusCode=<code>`, `[response] body=<json>`
14. HTTP 请求结束标记：`=== http end ===`

详细的解析逻辑由 `scripts/_lib/parse_trace.py` 实现。

## 双索引架构

### Action 索引

- **用途**：存储所有请求的结构化摘要信息
- **特点**：支持通过 `context.key` 直接检索
- **索引名格式**：`action-yyyy.mm.dd`

### Trace 索引

- **用途**：存储异常请求的完整执行轨迹
- **特点**：仅包含 error_code 的请求，不支持 context.key 直接检索
- **索引名格式**：`trace-yyyy.mm.dd`

### 关联机制

- **Action 索引的 `id` 字段 = Trace 索引的 `_id` 字段**
- 先在 action 索引中检索，再通过 id 关联到 trace

查询构造由 `scripts/_lib/es_query.py` 实现，字段类型由 `scripts/_lib/mapping.py` 管理。

## 查询策略

1. **从 Action 定位 Trace**：先在 action 中检索，再用 id 关联到 trace
2. **通过 correlation_id 追踪业务流**：查找同一业务流的所有请求
3. **通过 ref_id 追踪上下游调用**：定位上游请求和下游调用
4. **通过业务键检索**：使用 context 中的业务键（如 merchant_id）查找相关日志

具体的查询 DSL 由 `scripts/_lib/es_query.py` 根据 mapping 自动生成。
