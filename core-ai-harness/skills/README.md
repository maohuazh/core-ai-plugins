# Skills - 能力层

AI 可调用的技能，编排多个 gates 的复杂操作。

## 技能列表

| 技能 | 作用 | 状态 |
|------|------|------|
| `develop/` | 设计、实现、双阶段交叉审查和人工审批 | 原生工作流 |
| `design-review/` | 设计审查、授权修订、最多三次审查及默认模型兜底 | 原生工作流 |
| `code-review/` | 门禁、代码交叉审查、授权修复与复审 | 原生工作流 |
| `gate-scanner/` | 门禁扫描 | 现有技能 |
| `gate-fixer/` | 门禁修复 | 现有技能 |
| `project-onboard/` | 项目安装 | 现有技能 |
| `gate-report/` | 质量报告 | 现有技能 |

## 调用方式

AI 可以选择相关 Skill，也可以通过插件命名空间显式调用。三个审查入口读取同一份 [共享规约](../references/cross-review.md)。

```
/core-ai-harness:develop 需求文件.md
/core-ai-harness:design-review docs/design.md --fix
/core-ai-harness:code-review --fix
```
