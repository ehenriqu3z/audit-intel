# Runs Claude Code one task at a time until the phase completes, a task blocks, or the cap is hit.
# Claude never commits; review COMMIT_HANDOFF.md and run its git commands yourself.
# Run from the repo root. The script puts the project venv (.venv, a conda env) first on PATH itself,
# so `python`, `pytest`, `ruff` and `auditintel` always resolve to the pinned environment.
param([int]$MaxIterations = 3)

$venv = Join-Path $PSScriptRoot ".venv"
if (-not (Test-Path (Join-Path $venv "python.exe"))) { Write-Host "No .venv found at $venv. See GETTING_STARTED.md."; exit 1 }
$env:PATH = "$venv;$venv\Scripts;$venv\Library\bin;$env:PATH"
& python -c "import auditintel, duckdb, pytest" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "Preflight failed: .venv cannot import auditintel/duckdb/pytest. Run: .venv\python.exe -m pip install -e "".[dev]"""; exit 1 }
Write-Host "Preflight OK: $((Get-Command python).Source)"

$env:CLAUDE_CODE_USE_POWERSHELL_TOOL = "0"   # use Git Bash so the Bash(...) permissions below apply
New-Item -ItemType Directory -Force .loop | Out-Null
$prompt = "Follow the 'How each loop iteration works' section of CLAUDE.md exactly. Do one task only. Never run git commands that write. Regenerate COMMIT_HANDOFF.md, write .loop/status, and stop."
$tools = @("Read","Edit","Write","Glob","Grep",
  "Bash(python *)","Bash(pip install *)","Bash(pytest *)","Bash(ruff *)","Bash(auditintel *)",
  "Bash(git status*)","Bash(git diff*)","Bash(git log*)","Bash(mkdir *)","Bash(ls *)")

for ($i = 1; $i -le $MaxIterations; $i++) {
  Write-Host "=== Iteration $i of $MaxIterations ==="
  "UNKNOWN" | Set-Content .loop/status
  claude -p $prompt --permission-mode acceptEdits --allowedTools $tools --max-turns 80 |
    Tee-Object -FilePath .loop/loop.log -Append
  $status = (Get-Content .loop/status | Select-Object -First 1).Trim()
  Write-Host "Status: $status"
  if ($status -ne "CONTINUE") { break }
}

Write-Host ""
Write-Host "================ COMMIT HANDOFF ================"
if (Test-Path COMMIT_HANDOFF.md) { Get-Content COMMIT_HANDOFF.md } else { Write-Host "No COMMIT_HANDOFF.md was written. Check .loop/loop.log." }
Write-Host ""
Write-Host "Uncommitted changes (git status --short):"
git status --short
Write-Host "Review the diffs, then run the commands above yourself."
