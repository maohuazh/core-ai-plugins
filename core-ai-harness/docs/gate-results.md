# 门禁结果与会话提醒

## 执行与范围

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/_lib/gate_runner.py" --scope changed --json
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/_lib/gate_runner.py" --scope files --files "src/App.java,src/Other.java" --session-id "当前真实会话ID" --json
```

在 Skill 中用已展开的插件绝对路径；外部终端需自行填写真实路径。CLI 可以从其他工作目录调用，使用 --project-root 指定项目；所有外部门禁都在该项目目录执行。

- changed：staged + unstaged + untracked（遵守 Git ignore），去重并去掉当前已删除路径；只选择 Java。
- staged / unstaged：各自的 Git 路径集合；扫描这些文件的**当前工作树内容**，不是 Git index 内容的快照验证。
- all：项目 Java 文件；files：显式完整清单。分支中已提交的候选须自行收集并显式传入。
- 空范围、非 Git 目录、路径不存在或无效配置不能宣称检查通过。无法读取 diff、文件或配置会报告执行失败；没有待检文件标为 not_run。
- 路径排除统一按项目相对路径匹配，**/build/** 也匹配根目录 build/。
- 未传 --profile 时读取项目合并配置；只有明确覆盖时传 default/fbr。

## 结果与退出码

JSON 的 result 是 passed / failed / incomplete，gate_statuses 表示各检查执行状态：ok / skipped / error / not_run。ok 表示检查器完成，代码仍可能有 ERROR finding；判断通过须同时看 findings 和 result。

| 退出码 | 含义 |
|---|---|
| 0 | 没有 ERROR，也没有执行失败；仍须检查 result，可选门禁缺失或无文件时是 incomplete |
| 1 | 已运行的检查发现 ERROR，包括构建失败但没有源文件行号的情况 |
| 2 | 执行失败、required 门禁缺失、配置或输入错误；失败优先于违规 |

ast-grep/security 默认 required=true。可选 FBR 门禁可配置 required=true；缺少可选依赖时显式显示 skipped/incomplete，但不会仅凭缺失阻塞会话。若它是当前需求的必需验收项，仍须补齐后才能提交审批。

```toml
[gates.lint]
enabled = true
required = true
```

## Hook 与手动重扫

编辑后只运行 ast-grep/security；Hook 的 90 秒预算为两次各 30 秒的扫描、命令探测和处理开销留余量。深度 lint/error-prone/build 由 /gates、/gate-check 或 code-review 在阶段内集中运行，避免每次编辑完整构建。

SessionStart 提供当前 session_id。手动扫描附加同一 --session-id，更新对应项目/文件/门禁的提醒。没有 ID 时只输出检查结果，不清理其他会话状态。源码经 Bash 或外部编辑修改后，需显式重扫。

会话状态保存在 /tmp/core-ai-harness，以进程锁和原子替换避免覆盖。只有对应文件/门禁成功检查才清除旧错误，其他文件、其他项目、skipped/error/not_run 均不能代为清除。深度门禁错误不会被快速 Hook 清除；修复后需重跑该门禁。

旧格式只有总错误数，不能推断属于哪个文件；保守保留，完整 --scope all 且所有已启用检查实际完成后才清理旧计数。Stop 有 stop_hook_active 防循环，仅作提醒，不是不可绕过的审批或提交限制。

## 规则安装与迁移

新规则安装到 .claude/rules/core-ai-harness/，已有不同内容会保留并列出 conflicts；--force 不覆盖规则。旧版安装在 .claude/rules/ 根目录的同名规则保留并列为 legacy_paths，人工比较后处理重复项。不要自动删除项目自己的规则。
