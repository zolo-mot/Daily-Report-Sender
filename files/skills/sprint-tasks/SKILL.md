---
name: sprint-tasks
description: Create a sprint's tasks in Task Manager (tasks.otmops.com) from a development document and plan, e.g. "Create tasks of Deposit bonus 2027" or "make the task list for <feature>". Also use when the user asks which task key or branch name to use for a planned PR, or to move a Task Manager task by hand.
---

# Sprint tasks

The PM creates the sprint with two tasks ("Create development doc and plan", "Create task list"). The
developer writes the development doc and plan, then asks you to create the tasks. After that, task statuses
move by themselves:

| When | Status | How |
| :- | :- | :- |
| A Claude Code session works on a branch whose name has the task key | In progress | Stop hook, right away |
| `gh pr create` / `gh pr ready` / `git push` for that branch, PR open (draft = In progress) | In review | PostToolUse hook, right away |
| The PR is merged | Done | Daily report sync (4:40 PM and at send) |
| Work on the branch that is not in a Claude session (commits, open PRs) | In progress / In review | Daily report sync |

Statuses only move forward, and tasks assigned to someone else are never touched. That only works if
**every branch and PR carries its task key** (see "Branch and PR names" below).

Tool: `/usr/bin/python3 ~/.config/daily-report/tasks.py` (call it `tasks.py` below). If it says there is no
key, the developer puts their Task Manager API key (Task Manager → API page, **Read and write**) in
`~/.config/daily-report/tasks_key` with `chmod 600`. Never ask them to paste the key into the chat.

## Creating the tasks

1. **Find the inputs.** The development doc and plan in the current repo (ask for the path if more than one
   fits). The sprint: ask for its name, or run `tasks.py sprints` and pick the open sprint that matches the
   feature. Run `tasks.py list "<sprint>"` to see what is already there, including the PM's two tasks.
2. **One task per planned PR.** Status tracking follows PRs, so a task should be one PR's work. Use a task
   for several PRs only when the plan really ships it in parts (then see "Part of" below). Work owned by
   other teams (ops setup, another team's service) is not a task of ours unless the developer says so.
   For each task:
   - `title`: short, in the language of the sprint's existing tasks (the PM's two tasks show it).
   - `description`: first line `T-NN · MM/DD – MM/DD` (number in plan order, start and end day), then
     `PR <n> of <plan file>` and the requirement ids it covers (FR-…).
   - `labels`: exactly one or more of `BE`, `FE`, `MOBILE`, by where the code lives.
   - `importance`: `HIGH`, `MEDIUM` or `LOW`. Default `HIGH` for the critical path, `MEDIUM` otherwise.
   - `due`: `YYYY-MM-DD`, from the plan's schedule. Working days only (Mon–Fri). If the plan has no dates,
     ask for the finish date and spread the PRs in plan order. Flag any due date after the sprint's end.
   - `subtasks`: 2–4 short titles for the PR's main parts (optional). They get no assignee or due date.
   - `assignee`: the developer's own email is the default (leave it out). Set it only when the plan says
     another person owns the task.
3. **Show the table and wait.** Show the developer: T-NN, title, labels, importance, due, PR, sub-tasks.
   Create nothing until they say yes. Apply their corrections.
4. **Write the plan file** to your scratchpad (not the repo):

   ```json
   {
     "sprint": "2027 Deposit Bonus",
     "project": "MFTT",
     "tasks": [
       {
         "title": "Идэвхжүүлэх API",
         "description": "T-04 · 12/08 – 12/08\nPR 6 of doc/deposit-bonus/development.document.md · FR-6, FR-7",
         "labels": ["BE"],
         "importance": "HIGH",
         "due": "2026-12-08",
         "subtasks": ["Grant reservation + MT5 credit", "Idempotency and rollback"]
       }
     ]
   }
   ```

   `project` is optional; it is needed only if two projects have a sprint with that name.
5. **Dry run, then create.** `tasks.py create <file> --dry-run` checks the plan and the sprint and shows what
   would be made. Then `tasks.py create <file>`. A task whose title is already in the sprint is left as it
   is, so running it again after a failure is safe. Report the created keys and links.
6. **Record the keys in the plan.** Add a "Tasks" table to the plan (PR → task key → branch name, e.g.
   `feat/MFTT-37-client-deposit-bonus-grant`) so later
   sessions know which key each PR uses. Show the developer the change.
7. **PM's tasks.** If "Create task list" (or "Create development doc and plan") is assigned to the
   developer and finished, offer to close it: `tasks.py set <KEY> Done`.

## Branch and PR names

PRs are written with the team's `/pr` skill (motforex-library): title `type(scope): subject` with no task
key, and footers at the end of the body. The task key goes in the **branch** and in the `Refs:` footer:

- Branch: `<type>/<KEY>-<scope>-<2-4 word slug>`, e.g. `feat/MFTT-37-client-deposit-bonus-grant`. Create it
  yourself before running `/pr` (its `create` mode only names a branch when you are on the base branch, and
  that name has no key). The key in the branch is what moves the task to In progress in real time.
- Footer: `/pr` turns a branch key into `Refs: MFTT-37`. Check it is there; if not, add it as the last
  footer. One PR for several tasks: `Refs: MFTT-34, MFTT-36`.
- One task split over several PRs: only the **last** PR has the key in its branch and a `Refs:` footer. The
  earlier ones use a branch without the key and the footer `Part-of: MFTT-38` instead of `Refs:`. They move
  the task to In progress or In review, but merging them does not mark it Done.

When you start a planned PR in any repo, look up its key in the plan's Tasks table and create the branch
with it. If the work has no task, say so instead of guessing a key. A task that was closed too early can
be put back with `tasks.py set <KEY> "In progress"`; it then moves forward again as usual.

## By hand

- `tasks.py set MFTT-37 "In review"`: any status, any direction (statuses are listed by `tasks.py list`).
- `tasks.py sync <file>`: what the daily report runs; the file is a report draft's `.json`.
- Status changes and errors are logged in `~/.config/daily-report/tasks.log`.
