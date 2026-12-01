# Rules - AI 认知层

自然语言规则文档，AI Agent 在生成代码时自动阅读并遵守。

## 规则文件

- `fp-paradigm.md` - 函数式编程范式
- `architecture.md` - 分层架构约束
- `security.md` - 安全编码策略
- `code-style.md` - 通用代码风格
- `implementation-discipline.md` - 事实依据、输入只读、显式映射、最少转换、有职责的抽象与全调用链修正
- `fbr-java-boundaries.md` - 仅 FBR/core-ng：Mongo 映射、独立 interface、DTO/枚举命名、校验与注册
- `review-workflow.md` - 设计与代码交叉审查、最多三次、默认模型兜底及阶段审批

## 三通道交付机制

Rules 通过三种方式交付给 AI：

### 1. 项目级规则（推荐）
通过 `gate-install` 命令复制规则到目标项目的 `.claude/rules/core-ai-harness/` 目录，保留不同内容并报告冲突。
```bash
claude --plugin-dir /path/to/core-ai-plugins/core-ai-harness
/core-ai-harness:gate-install
```
项目级规则会在每次会话开始时自动加载。

### 2. SessionStart 注入
在会话开始时通过 `hookSpecificOutput.additionalContext` 注入规则摘要（≤10k 字符），同时提示双阶段审查入口和共享规约路径。
由 `hooks/session_start.py` 实现。

### 3. Skills 按需读取
Skills 可以读取完整的规则文件作为参考。

develop、design-review 和 code-review 显式读取实现规范；FBR 项目再读 FBR 边界规范。SessionStart 提供完整入口路径，摘要不能替代正文。新增规则随 `gate-install` 的现有复制流程安装，不需要另装插件。

## 本次会话提炼

[纠正依据与适用边界](../references/session-corrections-5dc939e5.md) 对应 Claude Code 会话 `5dc939e5-2bff-41fe-bd07-806b25f6f55e` 的用户原话、agent 行为和规则编号。项目专属决策与通用准则分开；这些语义规则由模型阅读和审查执行，没有新增声称能可靠判定它们的正则门禁。

## Rules vs Gates 的区别

```
Rules 说：  "避免使用传统 for 循环，优先使用 Stream API 处理集合操作"
             ↑ 自然语言，AI 理解意图

Gates 说：  pattern: for ($INIT; $COND; $UPDATE) { $BODY }
             ↑ AST pattern，机器精确匹配
```

Rules 是"道德准则"，Gates 是"法律条文"。
