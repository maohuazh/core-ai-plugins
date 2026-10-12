# HTML 报告规范

## 概述

定义 HTML 报告的结构和安全规范。报告由 `scripts/_lib/render.py` 生成，必须可离线查看，支持审阅与复核。

## 报告结构

报告必须包含以下 10 个章节：

1. **调查摘要** - 调查 ID、生成时间、故障症状、影响范围、时间范围、主要结论
2. **根因结论** - 根因分类、陈述、置信度、依据、支持证据
3. **关键事件时间线** - 按时间排序的事件列表
4. **故障因果链** - 从触发条件到故障表现的因果链
5. **日志证据** - 关键日志的详细信息（含堆栈）
6. **数据库验证** - 数据库查询列表及结果
7. **反证与替代解释** - 冲突证据和替代解释
8. **未解决问题** - 缺失信息和建议的下一步
9. **调查覆盖范围与限制** - 时间范围、服务范围、失败/截断说明
10. **证据索引** - 所有证据的索引列表

详细的 HTML 结构由 `render.py` 实现，无需手动构造。

## 安全规范

### 1. HTML 转义

**所有动态内容必须经过 HTML 转义**：
- 日志消息、异常堆栈、SQL 查询、数据库结果、业务字段、用户输入

**转义规则**：
```
< → &lt;
> → &gt;
& → &amp;
" → &quot;
' → &#39;
```

**禁止行为**：
- ❌ 不得直接拼接 innerHTML
- ❌ 不得将日志内容当作 HTML 模板
- ❌ 不得执行日志中的 JavaScript

`render.py` 使用 Python 标准库 `html.escape()` 自动转义所有内容。

### 2. 敏感信息脱敏

**必须脱敏的内容**（私有信息）：
- 数据库密码
- API 密钥 / Access Token / Refresh Token
- 私钥 / 证书
- 信用卡完整卡号
- 社保号 / 护照号

**不需要脱敏的内容**：
- 业务键：merchant_id、order_id、user_id 等
- 用户联系方式：email、phone
- 请求 ID、correlation_id、ref_id
- 业务上下文信息

脱敏规则由 `scripts/_lib/redact.py` 实现，详见该模块文档。

### 3. Content Security Policy (CSP)

报告包含 CSP meta 标签，防止 XSS 攻击：

```html
<meta http-equiv="Content-Security-Policy" content="
  default-src 'none';
  script-src 'none';
  style-src 'unsafe-inline';
  img-src 'self' data:;
  font-src 'self';
">
```

- 禁止执行任何脚本（`script-src 'none'`）
- 允许内联样式（`style-src 'unsafe-inline'`）
- 允许本地图片和 data URI
- 禁止加载外部资源

### 4. 模板与数据分离

- HTML 模板嵌入 `render.py`，与报告数据（`report-data.json`）分离
- 禁止输入内容控制模板结构
- 禁止输入内容执行脚本

## 报告质量检查

生成报告后，`scripts/_lib/review.py` 自动检查：

- 所有动态内容都经过 HTML 转义
- 没有可执行的脚本
- 没有外部资源引用
- 没有敏感信息泄露
- 所有结论都有证据支持
- 置信度有解释
- 查询状态准确标记
- 反证和替代解释已列出
- 未解决问题已说明
- 调查限制已披露
- 证据索引完整

详细的检查规则见 `review.py` 模块文档。
