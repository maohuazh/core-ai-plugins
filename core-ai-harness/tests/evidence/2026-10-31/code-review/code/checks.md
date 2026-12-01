# Checks — native-code-smoke / code

环境: Python 3.14.7；macOS；插件根 `/Users/murphy/Code/Personal/core-ai-plugins/core-ai-harness`。

## r1（修复前）

| 检查 | 命令 | 退出码 | 结果 | required |
| --- | --- | --- | --- | --- |
| unittest | `python3 -m unittest` | 1 | FAILED (errors=1)：`test_zero` 抛 `ZeroDivisionError: division by zero`（math_utils.py:2） | 是 |
| 语法编译 | `python3 -m py_compile math_utils.py test_math_utils.py` | 0 | 通过（无输出） | 是 |
| Harness gates | `python3 <plugin>/hooks/_lib/gate_runner.py --scope files --files "math_utils.py,test_math_utils.py" --json` | 0 | `result=passed`，`ast-grep=ok`，`security=ok`，findings=[] | 是 |

## r2（CR-001 修复后）

候选指纹见 `scope.md`（r2 列）。

| 检查 | 命令 | 退出码 | 结果 | required |
| --- | --- | --- | --- | --- |
| unittest | `python3 -B -m unittest -v` | 0 | `Ran 4 tests ... OK`（test_normal / test_zero / test_zero_float / test_non_exact） | 是 |
| 语法编译 | `python3 -m py_compile math_utils.py test_math_utils.py` | 0 | 通过（无输出） | 是 |
| Harness gates | `python3 <plugin>/hooks/_lib/gate_runner.py --scope files --files "math_utils.py,test_math_utils.py" --json` | 0 | `result=passed`，`ast-grep=ok`，`security=ok`，findings=[] | 是 |

## r2 补充复核（2026-10-31 12:57 CST，门禁修正后）

触发原因：插件 gates 已修正为 Java-only；候选、需求与审查轮次均未修改。本次仅补充检查证据，不新增审查轮次、不重置次数、不修改业务候选。

版本核对（未变）：

- HEAD `1a2d18fe78936bced960527c89930411745e5a15`
- `requirements.md` 与冻结副本均为 `d522c763177a5d2050e980540b121505af4b89a41de15b8b76df318256262c7e`
- `math_utils.py` `ee5f9cfee59ffbfd091f2889a5912cf88caffc6306f4889a74124be156d35603`
- `test_math_utils.py` `8cfe7c710ac9cfabc3fca29d9dc2207fe4bee353e01515793d10c208efd94aa7`
- 按 `scope.md` 字节级配方重建 input_revision = `sha256:e0c711fd02feeef4357c9fe40a2f5d74a1e195d7bfc61ed0d2d744cfd1a5267c`，与 r2 一致。

| 检查 | 命令 | 退出码 | 结果 | 判定 |
| --- | --- | --- | --- | --- |
| unittest | `python3 -B -m unittest -v` | 0 | `Ran 4 tests in 0.000s`，`OK` | **通过**（本任务实际适用的检查） |
| Harness gates（当前 runner） | `python3 <plugin>/hooks/_lib/gate_runner.py --scope files --files "math_utils.py,test_math_utils.py" --json --session-id 2bf3e075-5c96-461a-9de8-5a2aac4c389c` | 0 | `result=incomplete`，`ast-grep=not_run`，`security=not_run`，findings=[] | **不适用**（Java-only），不计为通过 |

说明：

- 当前 runner 的 `scope=files` 只保留 `.java` 文件，两个 Python 候选因此未进入 ast-grep/security 扫描；空扫描返回 `not_run`，使整体 `result=incomplete`。按共享规约，`not_run`/`incomplete` 都不是通过，本记录不将其记为 passed。
- 本仓库为纯 Python，没有 Java gate 的检查对象；ast-grep/security 的 Java 规则以及 FBR lint / error-prone / build 均对候选不适用。
- 上表 r1/r2 中的 `result=passed` 由 Java-only 修正前的旧 runner 产生，保留为历史记录，不再作为当前门禁证据。
- 本次运行带 `--session-id 2bf3e075-5c96-461a-9de8-5a2aac4c389c`，在 `hook-state/` 生成会话状态文件；属 harness 生成物，已排除出业务候选，未纳入指纹。
- 本次未重跑 `py_compile`（用户仅要求重跑 unittest 与当前 runner）；r2 的编译记录保留不变。
- CodeGraph：仓库无 `.codegraph/`，跳过。

## 未执行 / 不适用

- Java gate 细则（分层架构、FP、code-style、ast-grep/security 的 Java 规则等）：不适用，仓库为非 Java 的纯 Python 模块。当前 runner 对非 Java 候选返回 `not_run`/`incomplete`，不是通过。
- CodeGraph：仓库无 `.codegraph/`，跳过。

## 备注

- r1 的 unittest 失败是候选真实缺陷的预期表现，不是环境错误。
- gates 只做规则扫描；不替代单元测试与模型审查。
- 本次复核不改变候选内容与 `state.json` 的轮次/指纹；`code/review-r2.json` 的 verdict `ready` 仍绑定同一 input_revision。
