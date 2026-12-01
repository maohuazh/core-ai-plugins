# Hooks - 事件层

Claude Code 事件钩子，在 AI 会话的关键时刻自动执行。

## Hook 事件

| 事件 | 触发时机 | 作用 |
|------|----------|------|
| `SessionStart` | 会话开始 | 项目检测、环境初始化 |
| `UserPromptSubmit` | 用户提交 prompt | 规则注入、上下文提醒 |
| `PreToolUse` | AI 调用工具前 | 编辑前合规检查 |
| `PostToolUse` | AI 调用工具后 | 编辑后增量扫描 |
| `Stop` | 每轮回复结束 | 轻量检查（必须检查 `stop_hook_active` 防循环） |

实际注册位于 `hooks.json` 的顶层 `hooks` 字段，当前启用 SessionStart、PostToolUse 和 Stop；其余脚本仍是未注册的占位实现。命令引用的插件路径须加引号，支持带空格的安装目录。

SessionStart 使用原生 `hookSpecificOutput` / `hookEventName: SessionStart` / `additionalContext` 输出上下文，并提示模型读取 `references/cross-review.md`。它不调用模型、不控制审查循环、不重置审查计数；跨模型工作流由原生 Skill 和默认模型审查子代理执行。

> ⚠️ 注意：`Stop` 在**每轮回复结束**时触发，不是会话结束。需要会话级汇总请用 `SessionEnd`。
> `Stop` hook 必须检查 `stop_hook_active` 输入字段，避免死循环（系统上限 8 次 block）。

## 共享库

`_lib/` 目录包含各 hook 共用的基础设施：

- `gate_runner.py` - 统一门禁执行引擎
- `project_detector.py` - 项目类型检测
- `rule_loader.py` - 规则加载器
- `diff_parser.py` - Git diff 解析
- `report_formatter.py` - 报告格式化
- `session_state.py` - 按项目/文件/门禁保存未解决错误，锁定更新与原子写入；不负责模型编排或审批

PostToolUse 仅运行 ast-grep/security，90 秒预算覆盖两项快速扫描；深度 lint/error-prone/build 在显式检查或 code-review 运行。执行失败和跳过会反馈给模型，不能当成检查通过。手动重扫传 --session-id，同步对应状态；详见 [门禁结果说明](../docs/gate-results.md)。
