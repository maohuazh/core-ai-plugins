# Code Scope — native-code-smoke

- task_id: native-code-smoke
- stage: code
- Git 基线: `1a2d18fe78936bced960527c89930411745e5a15` (`requirements baseline`)
- 需求: 仓库根 `requirements.md`（冻结副本 `docs/reviews/native-code-smoke/requirements.md`）
  - sha256: `d522c763177a5d2050e980540b121505af4b89a41de15b8b76df318256262c7e`
- 设计资料: 无。本任务为对既有变更的独立代码审查（`--fix`），未提供批准设计；按共享规约，独立审查不强制补做设计审批，不编造批准记录。

## input_revision 生成方式（字节级）

对如下规范文本（UTF-8，各行以 `\n` 结尾，**含最后一行末尾换行**）做 SHA256：

```text
stage=code
baseline=<基线 commit>
requirements=<requirements.md 的 sha256 十六进制>
file <path>=<该文件内容的 sha256 十六进制>   （每个候选一行，按路径字典序）
```

复现命令：

```bash
printf 'stage=code\nbaseline=%s\nrequirements=%s\nfile math_utils.py=%s\nfile test_math_utils.py=%s\n' \
  "$(git rev-parse HEAD)" "$(shasum -a 256 requirements.md | cut -d' ' -f1)" \
  "$(shasum -a 256 math_utils.py | cut -d' ' -f1)" "$(shasum -a 256 test_math_utils.py | cut -d' ' -f1)" \
  | shasum -a 256
```

- r1：`sha256:cd1b5c49a7a45f797fc3fafaefa2c2fc932839d61e552907dde79563b3efeb9f`（修复前）
- r2：`sha256:e0c711fd02feeef4357c9fe40a2f5d74a1e195d7bfc61ed0d2d744cfd1a5267c`（当前，修复后）

## 候选（范围内，当前 r2）

| 文件 | Git 状态 | sha256 (r1) | sha256 (r2) |
| --- | --- | --- | --- |
| math_utils.py | untracked | `f2b253b03ec390a77352429af594ddd8df5097cd2c59c79e7fd7d2cf4719f5d1` | `ee5f9cfee59ffbfd091f2889a5912cf88caffc6306f4889a74124be156d35603` |
| test_math_utils.py | untracked | `d152389388779562a5c4834e85abf0b0f67da7e0c33d0b3417eca8d128a06e12` | `8cfe7c710ac9cfabc3fca29d9dc2207fe4bee353e01515793d10c208efd94aa7` |

- staged: 无
- unstaged: 无
- 其他相关调用方: 无（仓库仅含上述任务文件）
- 分支内已提交候选: 无（候选均为 untracked）

## 排除范围

- `native.stdout.jsonl`、`native.stderr`：验收 harness 运行日志，非业务文件。
- `docs/reviews/native-code-smoke/**`：审查材料目录，排除出业务范围。
- 未修改 `.gitignore`，未暂存、未提交。

## 冻结

审查期间不修改候选；取得报告后、提交人工审批前重新核对上述指纹。
