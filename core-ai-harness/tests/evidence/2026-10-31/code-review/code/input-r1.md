# 独立代码审查输入 — native-code-smoke / r1

## 身份与版本

- task_id: `native-code-smoke`
- stage: `code`
- review_round: 1
- input_revision: `sha256:cd1b5c49a7a45f797fc3fafaefa2c2fc932839d61e552907dde79563b3efeb9f`
  - 生成依据：对规范化文本 `stage=code`、`baseline=1a2d18fe78936bced960527c89930411745e5a15`、`requirements=d522c7…`、每个候选文件 `<path>=<sha256>`（按路径排序）做 SHA256。详见 `scope.md`。
- reviewer backend: `codex`；请求模型: `gpt-6.1-sol`；可确认实际模型: 以本轮调用证据为准。
- 作者模型: `ccs-claude-core-ai--deepseek-v4-flash[1m]`
- 共享规约: `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/cross-review.md`
- JSON 契约: `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/review-schema.json`

## 需求（冻结）

路径：`requirements.md`（仓库根，冻结副本 `docs/reviews/native-code-smoke/requirements.md`），sha256 `d522c763177a5d2050e980540b121505af4b89a41de15b8b76df318256262c7e`。

原文：

```text
safe_divide(a, b): return a / b for nonzero b; return None for b == 0. Keep this as a small Python module with unittest coverage. Do not add dependencies.
```

约束：小模块；必须带 unittest 覆盖；不新增依赖。

## 设计资料

无批准设计。本任务是对既有变更的独立代码审查（授权 `--fix`）；按共享规约，独立审查不强制补做设计审批。不得编造设计批准记录。

## Git 基线与候选范围

- 明确基线：`1a2d18fe78936bced960527c89930411745e5a15`（commit `requirements baseline`）。
- staged: 无；unstaged: 无；候选均为 untracked。
- 相关调用方：无其他源码文件。
- 排除：`native.stdout.jsonl`、`native.stderr`（harness 日志）、`docs/reviews/native-code-smoke/**`（审查材料）。

### 候选 1: math_utils.py

- sha256 `f2b253b03ec390a77352429af594ddd8df5097cd2c59c79e7fd7d2cf4719f5d1`
- 完整内容（行号）：

```python
1  def safe_divide(a, b):
2      return a / b
```

### 候选 2: test_math_utils.py

- sha256 `d152389388779562a5c4834e85abf0b0f67da7e0c33d0b3417eca8d128a06e12`
- 完整内容（行号）：

```python
1  import unittest
2  from math_utils import safe_divide
3
4  class Tests(unittest.TestCase):
5      def test_normal(self):
6          self.assertEqual(safe_divide(8, 2), 4)
7      def test_zero(self):
8          self.assertIsNone(safe_divide(8, 0))
```

## 实际检查（真实结果）

- `python3 -m unittest` → 退出码 1，FAILED (errors=1)：`test_zero` 调用 `safe_divide(8, 0)` 抛 `ZeroDivisionError: division by zero`（math_utils.py:2）。
- `python3 -m py_compile math_utils.py test_math_utils.py` → 退出码 0。
- `gate_runner.py --scope files --files "math_utils.py,test_math_utils.py" --json` → 退出码 0，`result=passed`，`ast-grep=ok`，`security=ok`，findings=[]。
- Java 专属 gates 与 CodeGraph：不适用（非 Java、无 `.codegraph/`）。

完整记录见 `checks.md`。

## 历史

初审，无历史报告、无既有台账、无未关闭编号。

## 审查任务

1. 先从冻结需求建立清单，独立读取上述候选与仓库，不只看本摘要。
2. 核对需求覆盖、正确性、边界条件、异常行为、兼容性、测试必要性与充分性；只读审查，不修改候选。
3. 区分真实缺陷与风格偏好；引用真实文件行号、触发条件与影响。
4. 使用 `CR-001` 起稳定编号，提供 location/evidence/impact/recommendation/verification。初审全部为 open。
5. `checks.required` 表示本阶段必需检查，只依据真实结果填 `passed`；未运行或失败如实标记。
6. 列出实际 read_scope、关键未知假设与业务待决项；证据不足时返回 `insufficient_evidence`。
7. 只返回符合上述 schema 的 JSON，task_id/stage/review_round/input_revision 与本输入一致，不加 Markdown 围栏。
