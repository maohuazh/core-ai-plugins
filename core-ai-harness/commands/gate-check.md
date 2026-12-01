---
description: "Check specific files with gates"
---

# Gate Check Command

Run gates on specific files to check for violations.

## Usage

```
/gate-check <file1> [file2] [file3] ...
```

## Examples

Check a single file:
```
/gate-check src/main/java/com/example/UserService.java
```

Check multiple files:
```
/gate-check file1.java file2.java file3.java
```

Check all Java files in a directory:
```
/gate-check src/main/java/**/*.java
```

## What it does

1. Validates that specified files exist and are Java files
2. Runs all enabled gates on the specified files
3. Displays findings grouped by severity
4. Returns 1 for ERROR findings, 2 for execution failure/required dependency missing, and 0 otherwise; empty/skipped checks are not passed

## Output Format

```
Gate Check Results: src/main/java/com/example/UserService.java

ERRORS:
  Line 45: no-traditional-for-loop
    Traditional for-loop detected. Use Stream API instead.

WARNINGS:
  Line 78: no-mutable-accumulator
    Mutable accumulator pattern. Consider using Stream.reduce() or collect().

Summary: 1 error, 1 warning
```

## Integration

This command uses the same gate runner as the PostToolUse hook.

Run the actual `hooks/_lib/gate_runner.py --scope files --files "comma-separated-list" --json` using the expanded plugin absolute path. Explicit commands run all enabled gates; PostToolUse runs only quick AST/security gates. Expand requested globs to real paths before invoking; include --session-id when known from SessionStart to sync reminders. See [result semantics](../docs/gate-results.md).

Requested files/options: $ARGUMENTS
