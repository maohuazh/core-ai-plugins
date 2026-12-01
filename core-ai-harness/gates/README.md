# Gates - 门禁执行层

配置为 gates/config.toml；目标项目 .claude/gates.toml 深度合并覆盖。支持 default/fbr profile。

| 门禁 | 能力与依赖 |
|---|---|
| ast-grep | Java FP/安全 AST 规则，fbr 另含 shape 规则；需要 ast-grep |
| security | 本地安全模式扫描器 |
| lint / error-prone | FBR 深度检查；通过 gate-install --kit 部署外部 JAR |
| build | FBR Gradle 构建；需要目标项目 gradlew 及构建依赖 |

使用 /core-ai-harness:gates 或 /core-ai-harness:gate-check；也可直接运行：

```bash
python3 /path/to/core-ai-harness/hooks/_lib/gate_runner.py --project-root /path/to/project --scope changed --json
```

门禁有未执行与失败状态，退出码 0 不单独证明全部通过。安装不会覆盖项目已有规则。范围、required 配置、退出码、会话状态与迁移说明见 [门禁结果说明](../docs/gate-results.md)。
