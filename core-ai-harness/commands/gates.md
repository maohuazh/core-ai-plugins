---
description: "Run all enabled gates on the codebase"
---

# Gates Command

Run all enabled gates on your codebase to check for violations.

## Usage

```
/gates [options]

Options:
  --scope <scope>    changed, all, staged, unstaged, files (default: changed)
  --files <list>     Comma-separated paths for scope=files
  --profile <name>   default, fbr (default: project configuration)
  --project-root    Target project directory (default: current directory)
  --session-id <id> Update the current session's file/gate reminders
  --json             Output results in JSON format
```

## Examples

Check all changed files:
```
/gates
```

Check all Java files in the project:
```
/gates --scope all
```

Check staged files only:
```
/gates --scope staged
```

Use FBR profile:
```
/gates --profile fbr
```

Get JSON output for integration:
```
/gates --json > results.json
```

## What it does

1. Detects project type (Java/Gradle, Java/Maven, Node, Python)
2. Loads enabled gates from config
3. Runs each gate on the specified files
4. Collects findings and displays results
5. Reports actual execution status; changed includes staged/unstaged/untracked current working-tree files, excluding deleted paths. Committed branch changes require an explicit candidate list.

## Exit Codes

- 0: No ERROR or execution failure; result can still be incomplete for optional skips/empty scope
- 1: Errors found
- 2: Gate execution/configuration failed or a required gate was skipped

## Integration

This command is a wrapper around `hooks/_lib/gate_runner.py`.

Read [result and session semantics](../docs/gate-results.md). Run the real runner with the requested arguments (do not merely explain the command):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/_lib/gate_runner.py" --scope changed --json
```

Replace the example scope with the user's options. Include --session-id when known from SessionStart; skipped/not_run are not passed. --scope staged checks current working-tree contents of staged paths.

Requested options: $ARGUMENTS
