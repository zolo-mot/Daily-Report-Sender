# Daily PR report

Every weekday at 5:00 PM your Mac posts a short report of your work to Google Chat: each pull request with what was done and how many hours it took. At 4:40 PM a local page opens so you can edit the draft before it goes out.

```
11.27 Report (Zolbayar):

*Mot Dashboard*
- Added wallet groups page with group limit editing (done) · 1.5h
    – Staff can change group limits with a reason
    – Clients can be moved to another group before market approval
- Extended product switcher with routing and session handling (in review) · 2h
    – Sign-in flows now route to onboarding
```

Each line is: summary (status) · hours worked today.

## How it works

Four parts, all on your Mac:

1. **Claude Code hook** (runs after every Claude reply). Saves a note of the session to your Obsidian vault under `Claude/Sessions/<repo>/`, and saves when you were active on which git branch to `~/.config/daily-report/sessions/`. It only reads files Claude Code already writes, so it costs no usage.
2. **GitHub and local repos** (at 4:40 PM). Finds the PRs you worked on today, plus unpushed or uncommitted work in your org's repos.
3. **Your Claude Code** (at 4:40 PM). Writes one summary line and up to 3 detail lines per task in a single small headless call.
4. **Review page and sender** (4:40–5:00 PM and after). You edit, then it posts to Google Chat.

| Time | What happens |
| :- | :- |
| all day | The hook records your Claude Code sessions. |
| 4:40 PM | Builds the draft and opens the review page. |
| 4:40–5:05 | Review page (localhost): edit the report in a rich-text editor (bold, italic, strikethrough, code, links, shown the way Google Chat shows them; pasting from Docs or Slack keeps that formatting), type the **hours** you spent on each task, then **Send now**, **Regenerate** or **Skip today**. Edits save as you type. A counter warns before Chat's 4,096-character limit. An amber bar at the top counts down to 5:00. |
| from 5:00 PM | Every 10 minutes: sends your edited draft, or builds a fresh one if you didn't edit, until it's sent or skipped. If the Mac was off or asleep, the next morning's run sends yesterday's report first. |

**Hours.** Each task's hours start from your Claude Code time on that task today, rounded to half hours. The hook saves each stretch you were active on a branch; a stretch ends when the session sits idle for more than 15 minutes. When the report is built, all of today's sessions are combined:
- Time on `main` counts toward the next branch you create in that repo the same day, even in another session.
- Two sessions on the same task at once count once. Two tasks at once split the time, so a day never adds up to more than the clock.
- Tasks with under about 15 minutes in Claude Code today get no hours.

Claude Code time is a lower bound: reading, testing in the browser, meetings and coding without Claude aren't seen. So check the hours box next to each task on the review page; it's pre-filled with that number, and whatever you type replaces it (empty removes it).

**Wording.** Your Claude Code writes the lines with `claude -p` using Haiku, with no tools and none of your settings, plugins or CLAUDE.md loaded. That's about 1–2k tokens per report, a tiny part of your plan's usage. It works from the day's commit messages and uses the PR description, the linked issue and the names of the changed files for context, so a vague PR title still gives a clear line. It also sees your previous report so it doesn't repeat a line word for word; work with nothing new to say starts with "Continued:". If Claude fails and you've put a [Groq](https://console.groq.com/keys) API key in `~/.config/daily-report/groq_key` (optional, not asked by the installer), Groq writes it instead; with neither, the line is the PR title and the details are that day's commit messages. The instructions the AI gets are in `prompt.txt`.

**Obsidian.** The vault at `~/Documents/Obsidian Vault` holds a note per Claude Code session (what you asked, what changed, which branches, key commands) and a daily note that gets your sent report. It's yours to browse; the report itself reads `~/.config/daily-report/sessions/`, because the background jobs aren't allowed into `~/Documents`.

**Work not on GitHub yet.** The script also looks at the git repos on your Mac (folders under your home, 4 levels deep). It only counts repos that belong to your GitHub organizations, so personal projects stay out. It picks up commits you haven't pushed and files you changed in the report window but haven't committed. That work is added to the PR on the same branch, or gets its own "in progress" line. To scan only certain folders, list them one per line in `~/.config/daily-report/workdirs`.

**Which PRs count.** The day runs from 5 PM of the previous workday to 5 PM today. Monday looks back to Friday. A PR is in the report if you authored or are assigned to it and either it was merged in that window or it has a commit by you in that window. Comments or reviews alone don't count.

| Status | Rule |
| :- | :- |
| done | merged in the window |
| in review | open, not a draft |
| in progress | open draft PR, or a branch linked to an open issue (from `gh issue develop` or the issue's **Create a branch**) that has your commits in the window and no PR yet. The line uses the issue title and links to the issue. |

Inside each project, lines are ordered done → in review → in progress.

**No PRs today?** The review page still opens at 4:40 with just the header, so you can type what you did (meetings, research). If you don't type anything, nothing is sent.

**Header.** `11.19 Report (Zolo):` with the name you give the installer. Leave it empty to use the name on your GitHub profile (or your login if that's empty too).

**When something fails** (GitHub down, login expired, Chat webhook rejected) you get a macOS notification instead of a silently empty report. Details are in `report.log` / `review.log`.

**Company data.** Your PR titles and descriptions, linked issue text, changed file names (including uncommitted ones on your Mac) and commit messages go to Anthropic through your own Claude account, and to Groq (a third-party AI service) only if you added a Groq key and Claude failed. File contents and code are never sent. Session notes and times stay on your Mac.

## Task Manager

Task Manager tasks ([tasks.otmops.com](https://tasks.otmops.com)) are created from your plan and then move by themselves as you work.

1. The PM creates the sprint with two tasks: "Create development doc and plan" and "Create task list".
2. You write the development doc and plan, then tell Claude Code: **"Create tasks of Deposit bonus 2027"**. The `sprint-tasks` skill reads the doc and plan and makes one task per planned PR, with due dates, labels (`BE`, `FE`, `MOBILE`) and importance. It shows you the table first and creates nothing until you agree. The tasks go into the PM's sprint as "To do", assigned to you. Running it again skips tasks that already exist.
3. Name each branch and PR after its task, and statuses follow:

| Status | When | How fast |
| :- | :- | :- |
| In progress | A Claude Code session works on `feat/MFTT-37-activation-api` (any branch with the key) | right away (Claude Code hook) |
| In review | `gh pr create`, `gh pr ready` or `git push` in Claude Code, and the PR is open and not a draft | right away (Claude Code hook) |
| Done | The PR is merged | at the daily report (4:40 PM and when it's sent) |

The daily report also catches anything the hooks missed, such as a PR opened on github.com or commits made outside Claude Code. Statuses only move forward, and tasks assigned to someone else are never changed. Merges aren't checked during the day, so a PR merged after the report shows up as Done the next day.

**Branch and PR names.** Write PRs with the team's `/pr` skill as usual (title `type(scope): subject`, no key). Put the task key in the branch, e.g. `feat/MFTT-37-client-deposit-bonus-grant`, and `/pr` adds the footer `Refs: MFTT-37` to the body; that footer is what links the PR to the task. One PR for several tasks: `Refs: MFTT-34, MFTT-36`. One task over several PRs: only the last PR has the key in its branch and `Refs:`; the earlier ones use a branch without the key and the footer `Part-of: MFTT-37`, which moves the task to In progress or In review but not Done.

**Key.** Make a **Read and write** key on Task Manager's API page; the installer asks for it and saves it in `~/.config/daily-report/tasks_key`. Without a key, the Task Manager part is off and the report works as before. To add one later: `printf '%s' 'your-key' > ~/.config/daily-report/tasks_key && chmod 600 ~/.config/daily-report/tasks_key`.

## Install (macOS)

You need [Homebrew](https://brew.sh), Claude Code (logged in), [GitHub CLI](https://cli.github.com) logged in (`gh auth login`) and `jq` (`brew install gh jq`).

1. Get a webhook for the Google Chat space: space name → **Apps & integrations** → **Webhooks** → **Add webhook**, then copy the URL.
2. Clone this repo, then run the installer and paste the webhook, your name and your Task Manager API key (optional, see above) when asked:

   ```
   sh install.sh
   ```

   It installs [Obsidian](https://obsidian.md) if it's missing, creates and opens the vault, copies the hook and the `sprint-tasks` skill to `~/.claude/`, adds the hooks to `~/.claude/settings.json` without touching your other hooks (backup: `~/.config/daily-report/state/settings.json.bak`), and schedules the 4:40 and 5:00 jobs.
3. **Restart Claude Code** (quit every open session) so the hook loads. Times only appear for sessions started after this.
4. Check it without sending anything:

   ```
   ~/.config/daily-report/report.sh --dry-run
   ```

## Update

```
~/.config/daily-report/report.sh update
```

This pulls the latest version into the folder you cloned and re-runs the installer. Your webhook, name, Groq key and project names are kept; new team projects are added to your `projects.json`. Running it twice is safe: the hook is only added once.

**Coming from a version without automatic hours** (before 11.29)? The update also installs Obsidian, the vault and the Claude Code hook, and now needs `claude` on your PATH. After it finishes, **restart Claude Code** so the hook loads. Hours only appear for work done after the restart.

**Coming from a version without `update`?** Do it by hand once: `cd` into your clone, then `git pull && sh install.sh`.

## Files

In `~/.config/daily-report`:

| File | What it is |
| :- | :- |
| `report.sh` | Builds, reviews and sends the report |
| `review.py`, `review.html`, `review.js`, `chat.js` | The 4:40 review page and its Chat-format editor |
| `polish.sh` | Asks Claude (or Groq) to word the report |
| `times.py` | Turns today's session stretches into hours per task |
| `local.sh` | Finds unpushed and uncommitted work in your local repos |
| `tasks.py` | Creates sprint tasks and moves their statuses (Task Manager) |
| `tasks_key` | Your Task Manager API key. Never share or commit it. |
| `tasks.log` | Every task status change and Task Manager error |
| `prompt.txt` | What the AI is asked to write |
| `sessions/` | One file per Claude Code session: repo, branch and active stretches, written by the hook |
| `projects.json` | Repo name → heading, e.g. `"frontend-motforex-dashboard": "Mot Dashboard"`. Repos not listed show their raw name. |
| `workdirs` | Optional: folders to scan for local repos, one per line (default: your home folder) |
| `name` | Your name for the header (optional) |
| `webhook`, `groq_key` | Your secrets. Never share or commit them. |
| `repo` | Path of your clone, used by `report.sh update` |
| `state/` | Drafts, sent/skipped markers (kept 7 days) and the settings backup |
| `report.log`, `review.log` | Output of the scheduled jobs |

Elsewhere:

| Path | What it is |
| :- | :- |
| `~/.claude/vault_context.py`, `~/.claude/vault_digest.py` | The Claude Code hook |
| `~/.claude/settings.json` | Hook entries for SessionStart, Stop, SessionEnd, PreCompact and PostCompact, plus `tasks.py` on Stop and PostToolUse (Bash) |
| `~/.claude/skills/sprint-tasks/` | The skill that creates sprint tasks from your plan |
| `~/Documents/Obsidian Vault/Claude/` | `Sessions/` notes, `Daily/` notes, `Templates/`, `Bases/` |
| `~/Library/LaunchAgents/com.$USER.daily-pr-*.plist` | The 4:40 and 5:00 jobs |

## Commands

| Command | What it does |
| :- | :- |
| `report.sh --dry-run` | Prints today's report. Sends nothing, changes nothing. |
| `REPORT_DATE=2026-11-18 report.sh --dry-run` | Same for an earlier day |
| `report.sh draft` | Rebuilds today's draft (overwrites your edits) |
| `report.sh review` | Opens the review page now |
| `report.sh update` | Pulls the latest version and reinstalls, keeping your settings |
| `report.sh` | Sends now. **Posts to the real chat.** |
| `tasks.py sprints` | Lists your Task Manager projects and their sprints |
| `tasks.py list "2027 Deposit Bonus"` | Your tasks in a sprint, with status |
| `tasks.py set MFTT-37 "In review"` | Sets a status by hand (any direction) |

`--dry-run` never changes Task Manager; `draft`, `review` and sending do (they sync task statuses). Run `tasks.py` as `/usr/bin/python3 ~/.config/daily-report/tasks.py`.

## Troubleshooting

- **"no PRs" but you worked today**: run `gh api user --jq .login`. If it fails, run `gh auth login` again. A PR with no new commit from you today and not merged today is left out on purpose.
- **No hours on a line**: check `ls ~/.config/daily-report/sessions` has files from today. If not, restart Claude Code (the hook loads at session start) and check `~/.claude/settings.json` has `vault_context.py` hooks. If it has files but the task still shows no time, the repo folder name differs from the GitHub repo name, or the work happened on a branch with a different name.
- **Lines are plain PR titles**: Claude couldn't be reached. Run `claude -p "hi"` in a terminal; if it asks you to log in, run `claude` once and log in.
- **Nothing sent at 5 PM**: the job retries every 10 minutes and catches up the next morning. Check `report.log`.
- **Review page didn't open**: check `review.log`. It only opens on weekdays.
- **A task didn't move**: check the branch name or the PR's `Refs:` footer has the key (`MFTT-37`, not `37`), that the task is assigned to you (or to nobody), and look in `~/.config/daily-report/tasks.log`. Restart Claude Code after installing so the hooks load.
- **Stop it**: `launchctl bootout gui/$(id -u)/com.$USER.daily-pr-report` (and `…daily-pr-review`). To stop the hook, remove the `vault_context.py` entries from `~/.claude/settings.json`.

## Limits

- The 5 PM cutoff and the `+08:00` timezone are fixed in `report.sh`.
- Hours only come from Claude Code sessions inside the repo's folder (folder name = GitHub repo name).
- Branches without a PR count only when they're linked to an open issue you're involved in, or when the work is on your Mac.
- Local work is read when the report is built (4:40 PM). Only the checked-out branch of each repo is looked at.
