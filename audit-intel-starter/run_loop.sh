#!/usr/bin/env bash
# Runs Claude Code one task at a time until the phase completes, a task blocks, or the cap is hit.
# Claude never commits; review COMMIT_HANDOFF.md and run its git commands yourself.
MAX_ITERATIONS="${1:-3}"
mkdir -p .loop
PROMPT="Follow the 'How each loop iteration works' section of CLAUDE.md exactly. Do one task only. Never run git commands that write. Regenerate COMMIT_HANDOFF.md, write .loop/status, and stop."

for i in $(seq 1 "$MAX_ITERATIONS"); do
  echo "=== Iteration $i of $MAX_ITERATIONS ==="
  echo "UNKNOWN" > .loop/status
  claude -p "$PROMPT" --permission-mode acceptEdits --max-turns 80 \
    --allowedTools "Read" "Edit" "Write" "Glob" "Grep" \
      "Bash(python *)" "Bash(pip install *)" "Bash(pytest *)" "Bash(ruff *)" "Bash(auditintel *)" \
      "Bash(git status*)" "Bash(git diff*)" "Bash(git log*)" "Bash(mkdir *)" "Bash(ls *)" | tee -a .loop/loop.log
  STATUS="$(head -n1 .loop/status | tr -d '[:space:]')"
  echo "Status: $STATUS"
  [ "$STATUS" = "CONTINUE" ] || break
done

echo; echo "================ COMMIT HANDOFF ================"
[ -f COMMIT_HANDOFF.md ] && cat COMMIT_HANDOFF.md || echo "No COMMIT_HANDOFF.md was written. Check .loop/loop.log."
echo; echo "Uncommitted changes:"; git status --short
echo "Review the diffs, then run the commands above yourself."
