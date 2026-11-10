# Getting Started: From Zero to the First Loop (Windows)

Run every command in **PowerShell** (Start menu, then "PowerShell"; not the x86 version). Each step ends with a check so you know it worked.

## 1. Get the go-ahead
Message Brayden to confirm two things: where the repo should live (Fastrics GitHub org or your account), and the time code to use. This is company IP.
**Check:** you know the GitHub owner for the repo.

## 2. Install the tools
```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
irm https://claude.ai/install.ps1 | iex
```
Close PowerShell and open a new window so PATH refreshes.
**Check:** `git --version`, `py -3.12 --version` and `claude --version` all print versions.

If you have never used git on this machine, also run:
```powershell
git config --global user.name "Your Name"
git config --global user.email "you@fastrics.com"
```

## 3. Allow local scripts to run (once per machine)
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```
If your laptop is managed and this is blocked, ask IT. The venv activation script and the loop script both need it.

## 4. Create the GitHub repo
On github.com: **New repository**, owner from step 1, name `audit-intel`, **Private**. Leave README, .gitignore and license unchecked so the repo starts empty.
**Check:** GitHub shows the "Quick setup" page with the repo URL.

## 5. Clone it outside OneDrive
OneDrive sync fights with virtual environments and file locks, so use a plain local folder:
```powershell
mkdir C:\dev -Force
cd C:\dev
git clone https://github.com/<owner>/audit-intel.git
cd audit-intel
```
**Check:** `git status` says you are on an empty branch with no commits yet.

## 6. Add the starter files
Unzip `audit-intel-starter.zip`, then copy the **contents** of the `audit-intel-starter` folder (not the folder itself) into `C:\dev\audit-intel`. Include the hidden `.gitignore`.
```powershell
Get-ChildItem -Force
Unblock-File .\run_loop.ps1
```
**Check:** the listing shows `CLAUDE.md`, `PLAN.md`, `PROGRESS.md`, `HUMAN_TASKS.md`, `GETTING_STARTED.md`, `run_loop.ps1`, `run_loop.sh` and `.gitignore`.

## 7. Create and activate the virtual environment
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
```
**Check:** the prompt starts with `(.venv)` and Python reports 3.12.x. Keep this window open; the loop must run from an activated venv.

## 8. Make the first commit yourself
```powershell
git add .gitignore CLAUDE.md PLAN.md PROGRESS.md HUMAN_TASKS.md GETTING_STARTED.md run_loop.ps1 run_loop.sh
git commit -m "Initial plan and loop instructions"
git push -u origin main
```
If git says your branch is `master`, use `git push -u origin master` instead.
**Check:** the files appear on GitHub, and `git status` shows a clean tree.

## 9. Sign in to Claude Code and sanity-check it
```powershell
claude
```
Sign in with your **work** Claude account, and trust the folder when asked. Then type:
`Read CLAUDE.md and PLAN.md and tell me in five lines what you will do first. Do not change any files.`
Confirm it describes T1.1 and says it will not commit, then type `/exit`.

## 10. Trial run: one task only
```powershell
.\run_loop.ps1 -MaxIterations 1
```
**Check:**
- `PROGRESS.md` has a T1.1 entry.
- `docs/learning/01-project-structure.md` exists.
- `COMMIT_HANDOFF.md` lists the files and git commands.

Review the diff (`git diff --stat` plus the files it flags), then run the commands from `COMMIT_HANDOFF.md` yourself.

## 11. Normal runs
```powershell
.\run_loop.ps1 -MaxIterations 3
```
Stop after **T1.2** and read the `docs/audit/` documents before letting it continue. After that, run in batches of 3 to 5 and follow `HUMAN_TASKS.md` after each session.

## If something goes wrong
- **The loop stops at once with status `UNKNOWN`:** open `.loop\loop.log`. It is usually a permission denial or an unrecognized flag. If a flag is rejected, remove it from `run_loop.ps1` (`--max-turns` is the likeliest).
- **`claude` is not found:** open a new PowerShell window and try again.
- **Activation is blocked:** repeat step 3.
