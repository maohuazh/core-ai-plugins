# Commands - 用户入口

用户在 Claude Code 中直接使用的斜杠命令。

## 命令列表

| 命令 | 作用 | 状态 |
|------|------|------|
| `/core-ai-harness:gates` | 门禁总控 | 现有命令 |
| `/core-ai-harness:gate-check` | 快速扫描 | 现有命令 |
| `/core-ai-harness:gate-install` | 安装到项目 | 现有命令 |

设计与代码审查使用原生 Skill 入口：`/core-ai-harness:develop`、`/core-ai-harness:design-review`、`/core-ai-harness:code-review`，详见 [插件说明](../README.md)。此索引位于 docs/，避免被当作额外的 README 斜杠命令。

## 使用示例

```bash
# 检查变更文件
/core-ai-harness:gates --scope changed

# 检查指定文件
/core-ai-harness:gate-check src/main/java/**/*.java

# 安装到当前项目
/core-ai-harness:gate-install
```
