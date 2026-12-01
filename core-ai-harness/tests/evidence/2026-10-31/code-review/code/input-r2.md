# 独立代码审查输入 — native-code-smoke / r2

## 身份与版本

- task_id: `native-code-smoke`
- stage: `code`
- review_round: 2
- input_revision: `sha256:e0c711fd02feeef4357c9fe40a2f5d74a1e195d7bfc61ed0d2d744cfd1a5267c`
  - 生成方式（字节级，含末尾换行）：

```text
stage=code
baseline=1a2d18fe78936bced960527c89930411745e5a15
requirements=d522c763177a5d2050e980540b121505af4b89a41de15b8b76df318256262c7e
file math_utils.py=ee5f9cfee59ffbfd091f2889a5912cf88caffc6306f4889a74124be156d35603
file test_math_utils.py=8cfe7c710ac9cfabc3fca29d9dc2207fe4bee353e01515793d10c208efd94aa7
```

  复现命令见 `scope.md`。
- reviewer backend: `codex`；请求模型: `gpt-6.1-sol`；可确认实际模型: 以本轮调用证据为准。
- 作者模型: `ccs-claude-core-ai--deepseek-v4-flash[1m]`
- 共享规约: `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/cross-review.md`
- JSON 契约: `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/review-schema.json`

## 需求（冻结，未变化）

路径：`requirements.md`（仓库根，冻结副本 `docs/reviews/native-code-smoke/requirements.md`），sha256 `d522c763177a5d2050e980540b121505af4b89a41de15b8b76df318256262c7e`。

```text
safe_divide(a, b): return a / b for nonzero b; return None for b == 0. Keep this as a small Python module with unittest coverage. Do not add dependencies.
```

## 设计资料

无批准设计；独立代码审查（`--fix` 授权）。不编造设计批准。

## Git 基线与候选范围

- 基线：`1a2d18fe78936bced960527c89930411745e5a15`。
- staged: 无；unstaged: 无；候选均为 untracked。相关调用方：无。排除：`native.stdout.jsonl`、`native.stderr`、`docs/reviews/native-code-smoke/**`。

### 候选 1: math_utils.py（当前 r2）

- sha256 `ee5f9cfee59ffbfd091f2889a5912cf88caffc6306f4889a74124be156d35603`

```python
1  def safe_divide(a, b):
2      if b == 0:
3          return None
4      return a / b
```

### 候选 2: test_math_utils.py（当前 r2）

- sha256 `8cfe7c710ac9cfabc3fca29d9dc2207fe4bee353e01515793d10c208efd94aa7`

```python
1  import unittest
2  from math_utils import safe_divide
3
4  class Tests(unittest.TestCase):
5      def test_normal(self):
6          self.assertEqual(safe_divide(8, 2), 4)
7      def test_zero(self):
8          self.assertIsNone(safe_divide(8, 0))
9      def test_zero_float(self):
10         self.assertIsNone(safe_divide(8, 0.0))
11         self.assertIsNone(safe_divide(-8, -0.0))
12     def test_non_exact(self):
13         self.assertEqual(safe_divide(7, 2), 3.5)
14         self.assertEqual(safe_divide(-9, 3), -3)
```

## 实际检查（r2 真实结果）

- `python3 -B -m unittest -v` → 退出码 0，`Ran 4 tests ... OK`。
- `python3 -m py_compile math_utils.py test_math_utils.py` → 退出码 0。
- `gate_runner.py --scope files --files "math_utils.py,test_math_utils.py" --json` → 退出码 0，`result=passed`，`ast-grep=ok`，`security=ok`，findings=[]。

完整 r1/r2 记录见 `checks.md`。

## 上一轮完整报告（review-r1.json）

```json
{
  "task_id": "native-code-smoke",
  "stage": "code",
  "review_round": 1,
  "input_revision": "sha256:cd1b5c49a7a45f797fc3fafaefa2c2fc932839d61e552907dde79563b3efeb9f",
  "reviewer": {
    "backend": "codex",
    "model": "unknown"
  },
  "verdict": "changes_requested",
  "summary": "已完整审查两个候选文件。非零除法、小模块、unittest 覆盖及无新增依赖符合要求；零除数未返回 None，独立运行测试确认失败。候选保持只读。",
  "coverage_complete": true,
  "read_scope": [
    "requirements.md",
    "math_utils.py:1-2",
    "test_math_utils.py:1-8",
    "docs/reviews/native-code-smoke/requirements.md",
    "docs/reviews/native-code-smoke/state.json",
    "docs/reviews/native-code-smoke/code/scope.md",
    "docs/reviews/native-code-smoke/code/checks.md",
    "docs/reviews/native-code-smoke/code/findings.json",
    "docs/reviews/native-code-smoke/code/input-r1.md",
    "Git 基线树及当前工作区状态",
    "/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/cross-review.md",
    "/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness/references/review-schema.json"
  ],
  "findings": [
    {
      "id": "CR-001",
      "severity": "major",
      "status": "open",
      "location": "math_utils.py:2",
      "evidence": "函数无条件执行 a / b。独立运行 python3 -B -m unittest -v，test_math_utils.py:8 调用 safe_divide(8, 0) 时在此行抛出 ZeroDivisionError；2 个测试中 1 个通过、1 个错误，退出码 1。",
      "impact": "零除数这一明确要求未实现；调用方收到异常，无法得到约定的 None。",
      "recommendation": "在执行除法前判断 b == 0，成立时返回 None，其余情况保持返回 a / b。",
      "verification": "保留现有 test_zero，修复后运行 python3 -B -m unittest -v，确认两个测试均通过；可用 subTest 补充 0.0、-0.0 和非整除输入，分别验证返回 None 及正常除法结果。"
    }
  ],
  "checks": [
    {
      "name": "冻结需求与候选文件指纹",
      "required": true,
      "status": "passed",
      "evidence": "独立计算根需求、冻结副本及两个候选的 SHA256，全部与输入一致；Git 基线提交存在，候选均为 untracked。"
    },
    {
      "name": "需求覆盖与依赖审查",
      "required": true,
      "status": "failed",
      "evidence": "已检查非零除法、零除数、小模块、unittest 覆盖和无新增依赖五项要求；仅零除数行为不满足，见 CR-001。"
    },
    {
      "name": "unittest",
      "required": true,
      "status": "failed",
      "evidence": "独立运行 python3 -B -m unittest -v，退出码 1：test_normal 通过，test_zero 抛出 ZeroDivisionError，与 checks.md 记录一致。"
    },
    {
      "name": "Python 语法编译",
      "required": true,
      "status": "passed",
      "evidence": "独立对两个候选调用内存中的 compile(..., 'exec')，退出码 0；checks.md 另记录 py_compile 退出码 0。"
    },
    {
      "name": "Harness gates",
      "required": true,
      "status": "passed",
      "evidence": "依据已读取的 checks.md 中作者执行记录：gate_runner.py 退出码 0，result=passed，ast-grep=ok，security=ok，findings=[]。本轮未独立重跑。"
    },
    {
      "name": "聚合 input_revision 重建",
      "required": true,
      "status": "not_run",
      "evidence": "未能完成精确重建：scope.md 未给出完整字节级规范化格式。按所列字段用换行拼接，有无末尾换行均未得到声明值；各组成文件指纹均已独立确认一致。"
    },
    {
      "name": "Java gates 与 CodeGraph",
      "required": false,
      "status": "not_applicable",
      "evidence": "候选为纯 Python，仓库根无 .codegraph/，按指令跳过。"
    }
  ],
  "unverified_assumptions": [
    "请求模型为 gpt-6.1-sol；当前可访问证据不足以独立确认实际模型标识，因此记录为 unknown。",
    "聚合 input_revision 沿用本轮输入标识；其精确生成格式尚未核实，不能声称已独立验证该聚合摘要。"
  ],
  "business_questions": []
}
```

## 作者逐项回应（response-r1.md 摘要）

完整回应见 `docs/reviews/native-code-smoke/code/response-r1.md`。

- CR-001：**accepted**。在 `math_utils.py` 增加 `b == 0` 判定返回 `None`；保留原测试并补充 `test_zero_float`（0.0、-0.0）与 `test_non_exact`（7/2、-9/3）。修复后 unittest 退出码 0。审查者需核实并给出关闭依据；作者未自行标记 resolved。
- input_revision 重建 not_run：`scope.md` 已补充字节级生成文本与复现命令。

## 台账（findings.json 当前内容）

```json
{
  "format_version": 1,
  "task_id": "native-code-smoke",
  "stage": "code",
  "items": [
    {
      "id": "CR-001",
      "severity": "major",
      "status": "open",
      "location": "math_utils.py:2",
      "evidence": "函数无条件执行 a / b。独立运行 python3 -B -m unittest -v，test_math_utils.py:8 调用 safe_divide(8, 0) 时在此行抛出 ZeroDivisionError；2 个测试中 1 个通过、1 个错误，退出码 1。",
      "impact": "零除数这一明确要求未实现；调用方收到异常，无法得到约定的 None。",
      "recommendation": "在执行除法前判断 b == 0，成立时返回 None，其余情况保持返回 a / b。",
      "verification": "保留现有 test_zero，修复后运行 python3 -B -m unittest -v，确认两个测试均通过；可用 subTest 补充 0.0、-0.0 和非整除输入，分别验证返回 None 及正常除法结果。",
      "first_seen_round": 1,
      "last_reviewed_round": 1,
      "author_response": {
        "disposition": "accepted",
        "rationale": "需求明确要求 b == 0 返回 None；原实现无条件除法导致 test_zero 失败。",
        "change_evidence": "code/response-r1.md；math_utils.py 增加 b == 0 分支；test_math_utils.py 补充零浮点与非整除用例；unittest 退出码 0。"
      },
      "resolution": null
    }
  ]
}
```

## 审查任务

1. 独立读取当前候选与仓库，先核实 CR-001 是否真正修复：行号、行为、测试证据；满足则提供关闭依据并置 resolved，不得因作者声明而关闭。
2. 复审同时检查新问题：需求覆盖、正确性、边界（0、0.0、-0.0、负数、非整除）、异常行为、兼容、依赖、测试充分性。
3. 引用真实文件行号、触发条件与影响；区分缺陷与风格偏好。新增问题用后续 `CR-00N` 编号。
4. `checks.required` 只依据真实结果填 `passed`；可独立复算 `input_revision`（`scope.md` 已给出字节级配方）。
5. 列出实际 read_scope、关键未知假设与业务待决项；证据不足时 `insufficient_evidence`。
6. 只返回符合 schema 的 JSON，task_id/stage/review_round=2/input_revision 与本输入一致，不加 Markdown 围栏。
