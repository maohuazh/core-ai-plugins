# 设计与代码的模型交叉审查规约

Claude Code 主会话负责设计、实现、修改和调用审查者。首选 Codex CLI / `gpt-6.1-sol`；不可访问时使用插件原生 `review-fallback` 子代理。只使用 Claude Code 与 Codex，不新增执行器、后台编排服务或第三方审查插件。

这是模型执行的工作规约；原生权限约束工具访问，现有 gates 检查代码规则。它不是不可绕过的审批状态机，门禁通过也不等于模型审查通过。

## 范围与授权

- 完整流程 `/core-ai-harness:develop`：设计 → 交叉审查/修订 → 人工批准设计 → 实现/测试 → 交叉代码审查/修复 → 人工批准代码。
- 独立入口 `/core-ai-harness:design-review`、`/core-ai-harness:code-review`：仅要求 review 时只读报告；明确授权修订/修复、传 `--fix` 或进入已授权的 develop 阶段后才自动修改复审。
- 作者推荐使用已配置为 DeepSeek V4.1 Flash 的 Claude Code。尊重当前模型及用户指定，不重写 API、密钥或全局配置；不能确认模型身份时记为 unknown。
- 沿用本会话已有明确批准和授权，不重复审批。批准绑定需求和设计版本；实质改变业务范围或设计约束时回到设计阶段确认。
- 自动循环内自行读需求、查源码、回应和修改。关键业务条件无法查证时集中记录为待决项，不编造答案，不逐项打断用户。
- 仓库有 `.codegraph/` 时先用 CodeGraph 定位源码；没有则跳过，不自行建索引。给兜底子代理提供已取得的 CodeGraph 证据，它不执行任意 shell。

## 每阶段最多 3 次

同一任务的 design、code 阶段分别计数，各有 `review_round` 1—3：初审一次，最多两次修改后的复审。修复、切换模型、重新调用 Skill、重命名目录或压缩上下文不能清零；只有任务范围确实改变且用户授权新任务时才另建 task_id。

1. 发起审查前持久化本阶段轮次，首次为 1，复审加 1；恢复任务先读状态与历史，不能从 1 重来。
2. Codex 访问失败不产生有效报告；兜底补成本次审查，沿用同一轮次。每轮最多一次 Codex 尝试；切换后本阶段不再探测 Codex。
3. 空报告、格式错误或错误输入版本不是通过；需要再次请求审查时占下一轮，不以格式重试扩大预算。兜底也不可用时集中报告失败。
4. 通过可提前结束，不为凑足三次制造修改。
5. 第三次仍有阻塞/重要问题、证据不足或随后产生未经复审的修改，标记 `needs_attention`，不发起第四次，不把未复审修复标为通过。

## 文件交接与恢复

按 [记录模板与一致性检查](review-records.md) 初始化或恢复 state.json、findings.json 和 approval.md；保留已有计数、批准与历史，不临时发明另一套格式。恢复后和提交审批前逐项执行该文档的检查。

在目标项目 `docs/reviews/<task-id>/` 保存材料；用户已约定其他位置时沿用。先记录已有工作区改动，只处理任务范围，不覆盖无关改动，不自动暂存或提交材料。

```text
<task-id>/
  requirements.md                 # 冻结需求与约束
  state.json                      # 各阶段计数、backend、输入版本、批准记录
  design/
    design-v1.md                  # 修订另存新版本
    input-r1.md                   # 后续 r2/r3
    review-r1.json
    response-r1.md
    findings.json                 # 持久台账
    approval.md
  code/
    scope.md                      # Git 基线、候选、未跟踪文件、排除项
    checks.md                     # 真实命令、退出码、结果与未执行项
    input-r1.md
    review-r1.json
    response-r1.md
    findings.json
    approval.md
```

`state.json` 至少记录 task_id、需求版本、当前阶段，以及 design/code 各自的 review_round、backend（codex/claude-default）、降级原因、input_revision、status 和人工批准记录。status 为 `drafting` / `reviewing` / `revising` / `awaiting_approval` / `approved` / `needs_attention`。approved 只来自用户对相应版本的明确批准，不能来自模型或退出码。

设计 input_revision 绑定需求与设计内容的 SHA256；代码 input_revision 绑定批准设计、明确的 Git 基线、候选变更和范围内未跟踪文件内容。使用 Git 和系统哈希工具，保存生成依据与覆盖范围；不要仅用分支名或 HEAD 代表未提交变更。无法确认版本一致性时不能通过。

审查期间不并行修改候选；取得报告后、提交人工审批前再次确认版本，变化后沿用剩余次数复审。每次提供完整候选、上一轮报告和台账，不能只提供作者摘要。

## 原生 Codex 调用

读取 [review-prompt.md](review-prompt.md)，填入真实内容生成 input-rN.md；报告符合 [review-schema.json](review-schema.json)。

在同一次 Bash 调用中，先安全地为以下变量赋值：`HARNESS_PLUGIN_ROOT` 为调用 Skill 中已展开的插件绝对路径，`HARNESS_REVIEW_DIR` 为本任务 design/code 目录，`HARNESS_REVIEW_ROUND` 为 1、2 或 3。读取引用文件不会再次展开 `${CLAUDE_PLUGIN_ROOT}`，不要假设 shell 已设置该变量，不使用 eval。

```bash
codex exec \
  --model gpt-6.1-sol \
  -c 'model_provider="openai"' \
  -c 'model_reasoning_effort="high"' \
  -c 'approval_policy="never"' \
  --sandbox read-only \
  --output-schema "$HARNESS_PLUGIN_ROOT/references/review-schema.json" \
  --output-last-message "$HARNESS_REVIEW_DIR/review-r$HARNESS_REVIEW_ROUND.json" \
  - < "$HARNESS_REVIEW_DIR/input-r$HARNESS_REVIEW_ROUND.md"
```

在项目根目录运行，需要时使用原生 `--cd`。沿用已有账号的 OpenAI 访问配置，核对 model/provider；配置指向其他服务时，不能仅凭模型字符串声称完成 GPT 跨模型审查。

用 Claude Code 的原生 Bash/任务超时管理限制等待（默认每次最多 10 分钟，服从项目更短限制），不安装 timeout 工具或构建包装器。转后台则继续等待；确认超时后先停止原任务再兜底，避免并发回写。保留诊断并过滤密钥。

退出码 0 仅表示调用结束。读取本轮非空报告，确认 schema、task_id、stage、轮次和 input_revision 后再判断内容；不读取旧报告充当新结果。

## 访问故障时兜底

条件：CLI 不存在、认证/额度/限流问题、网络错误、服务不可用、目标模型不可访问或调用超时。权限策略明确禁止 Codex 时尊重限制，记录原因并使用已授权的兜底能力，不扩大权限。

正常的 changes_requested、insufficient_evidence、测试失败、代码问题或格式错误都不是访问故障，不能据此换审查者寻求通过。

1. 保留原因，将本阶段 backend 改为 claude-default；本阶段后续保持兜底，下一个阶段可以重新尝试 Codex。
2. 用 Agent 工具调用插件加载的 `review-fallback`，按宿主展示的名称定位；不另启动 `claude -p`，不在作者主会话自审。
3. 不传 model 参数；子代理定义也不固定 model，遵循本地默认选择（含默认子代理模型配置），不硬编码 sonnet/opus 或假定是 Claude 系列。
4. 使用新独立上下文，提供本轮 input、schema、共享规约路径、历史台账及必要 CodeGraph 证据；它只读返回 JSON，由主会话保存到同一 review-rN.json。
5. 记录实际可确认模型，无法确认填 unknown 并说明。与作者相同时标记“同模型独立上下文审查”。兜底通过可提交人工审批，但不得标为 GPT 或跨模型通过。

## 问题闭环与通过条件

设计用 DR-001 等编号，代码用 CR-001 等编号。台账保留 severity（blocker/major/minor）、状态、位置、证据、影响、建议和验证方法。gate ERROR 必须处理，不能降级为 minor 绕过门禁。

- 作者逐项记录接受/部分接受/不接受/待验证及依据。接受则自动修改；不接受则提供需求/源码证据交审查者复核。
- 只有审查者核实修订并提供关闭证据后才 resolved；漏提、换编号、降低未关闭问题等级都不会关闭原问题。
- 复审同时检查新问题；关注正确性、并发幂等、权限、兼容、数据一致性、异常恢复与必要测试，不凑风格问题。
- ready 要求关键需求/证据齐备、无开放 blocker/major、无关键未知假设和业务待决项、本阶段 required 检查通过、报告绑定当前输入版本。
- 设计阶段不要求未来实现测试已经运行，但关键设计假设须有依据。代码阶段作者运行适当测试和 gates，审查者核实真实结果；not_run/skipped 不算 passed。不适用的检查须说明理由。
- gates 的退出码 2 表示执行失败或 required 门禁缺失，不能当成代码通过。可选门禁缺失也要披露为 incomplete；若该门禁是当前任务的 required 检查，补齐前不能 ready。手动重扫时传已知的 --session-id，同步清除对应文件/门禁的遗留提醒。

结束时生成 approval.md，链接最终候选、修改差异、每轮报告、台账和检查结果，集中列出未决项。结论标为“跨模型审查通过”“兜底审查通过”或“未通过/证据不足”，列出实际 reviewer/model 和降级原因。前两种仍为 awaiting_approval，只有人工批准才推进下一步。

达到上限、审查者均不可用或关键证据无法获得时 needs_attention，集中报告，不逐项要求人工修复，不伪造通过。代码批准不自动授予提交、合并、发布或部署权限。

## 官方依据

- [Claude Code Skills](https://code.claude.com/docs/en/skills)：工作流和工具预授权。
- [Claude Code Subagents](https://code.claude.com/docs/en/sub-agents)：独立上下文、默认模型选择与工具限制。
- [Codex 非交互模式](https://learn.chatgpt.com/docs/non-interactive-mode)：exec、只读沙箱、schema 和结果文件。

核对日期：2026-10-30。插件加载和本地契约校验不等于真实模型协作验收。
