#!/usr/bin/python3
"""Task Manager: create a sprint's tasks from a plan, and move tasks forward as their branches and PRs move.

  tasks.py sprints [PROJECT]          list projects and their sprints
  tasks.py list "SPRINT"              your tasks in a sprint, with status
  tasks.py create PLAN.json [--dry-run]
  tasks.py set KEY "STATUS"           set a status by hand (any direction)
  tasks.py sync REPORT.json           report items (branch, title, body, status) → task statuses
  tasks.py hook                       Claude Code Stop / PostToolUse hook (reads the payload on stdin)
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

HERE = Path(os.environ.get("REPORT_DIR", Path.home() / ".config/daily-report"))
API = os.environ.get("TASKS_URL", "https://tasks.otmops.com/api/v1")
CACHE = HERE / "state/tasks.json"
LOG = HERE / "tasks.log"
KEY = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]*-[0-9]+)(?![0-9])")
PART_OF = re.compile(r"part[- ]of:?[ \t]+((?:[A-Za-z][A-Za-z0-9]*-[0-9]+(?:[ \t]*,[ \t]*|[ \t]+and[ \t]+|[ \t]+)?)+)", re.I)
REFS = re.compile(r"^[ \t]*refs?:[ \t]*(.+)$", re.I | re.M)  # the /pr skill's footer, e.g. "Refs: MFTT-34"
PR_COMMAND = re.compile(r"\bgh\s+pr\s+(create|ready|merge|edit)\b|\bgit\s+push\b")
STAGES = ("in progress", "in review", "done")
IMPORTANCE = ("LOW", "MEDIUM", "HIGH")
CATEGORY = {"TODO": 0, "IN_PROGRESS": 1, "DONE": 2}
os.environ["PATH"] = f"{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"


class ApiError(Exception):
    pass


def log(line):
    with open(LOG, "a") as out:
        out.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")


def token():
    try:
        return (HERE / "tasks_key").read_text().strip()
    except OSError:
        return ""


def call(method, path, body=None, query=None):
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = None if body is None else json.dumps(body).encode()
    for attempt in range(4):
        request = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < 3:
                time.sleep(int(error.headers.get("Retry-After") or 5))
                continue
            raise ApiError(f"{method} {path}: {error.code} {error.read().decode(errors='ignore')[:300]}")
    raise ApiError(f"{method} {path}: rate limited")


def one(reply, name):
    return reply.get(name, reply) if isinstance(reply, dict) else reply


def load_cache():
    try:
        cache = json.loads(CACHE.read_text())
    except (OSError, ValueError):
        cache = {}
    today = date.today().isoformat()
    if cache.get("day") != today:
        cache = {"day": today, "reached": cache.get("reached", {}), "skip": {}, "statuses": {}}
    return cache


def save_cache(cache):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache))


def me(cache):
    if not cache.get("me"):
        cache["me"] = one(call("GET", "/me"), "user")["email"].lower()
    return cache["me"]


def project_keys(cache):
    if "projects" not in cache:
        cache["projects"] = [p["key"] for p in call("GET", "/projects").get("projects", [])]
    return cache["projects"]


def project(key, cache=None):
    reply = one(call("GET", f"/projects/{key}"), "project")
    if cache is not None:
        cache["statuses"][key] = reply.get("statuses", [])
    return reply


def statuses(key, cache):
    if key not in cache["statuses"]:
        project(key, cache)
    return cache["statuses"][key]


def keys_in(text, known):
    found = [k.upper() for k in KEY.findall(text or "")]
    return list(dict.fromkeys(k for k in found if k.rsplit("-", 1)[0] in known))


def part_of_keys(body, known):
    return list(dict.fromkeys(k for block in PART_OF.findall(body or "") for k in keys_in(block, known)))


def refs_keys(body, known):
    return list(dict.fromkeys(k for line in REFS.findall(body or "") for k in keys_in(line, known)))


def target_status(board, stage):
    """The status a stage maps to: In progress / In review / Done, by category, 'review' in the name."""
    work = [s for s in board if s["category"] == "IN_PROGRESS"]
    review = [s for s in work if "review" in s["name"].lower()]
    if stage == "done":
        pick = [s for s in board if s["category"] == "DONE"]
    elif stage == "in review":
        pick = review or [s for s in work if s not in review]
    else:
        pick = [s for s in work if s not in review] or work
    return pick[0]["name"] if pick else None


def rank(board, name):
    for i, s in enumerate(board):
        if s["name"] == name:
            return CATEGORY.get(s["category"], 0), i
    return 0, -1


def advance(key, stage, cache, why):
    """Move a task forward to the stage's status. Never moves back; leaves others' tasks alone."""
    want = STAGES.index(stage)
    if cache["reached"].get(key, -1) >= want or key in cache["skip"]:
        return None
    try:
        task = one(call("GET", f"/tasks/{key}"), "task")
    except ApiError as error:
        cache["skip"][key] = str(error)[:100]
        log(f"{key}: skipped, {error}")
        return None
    owner = ((task.get("assignee") or {}).get("email") or "").lower()
    if owner and owner != me(cache):
        cache["skip"][key] = f"assigned to {owner}"
        return None
    board = statuses(task["project"]["key"], cache)
    current, target = (task.get("status") or {}).get("name"), target_status(board, stage)
    if not target or rank(board, current) >= rank(board, target):
        cache["reached"][key] = want
        return None
    call("PATCH", f"/tasks/{key}", {"status": target})
    cache["reached"][key] = want
    log(f"{key}: {current} → {target} ({why})")
    return f"{key}: {current} → {target}"


def apply(items, cache):
    """items: report rows with branch, title, body and status ('in progress' | 'in review' | 'done')."""
    known, moved = project_keys(cache), []
    for item in sorted(items, key=lambda i: -STAGES.index(i["status"]) if i.get("status") in STAGES else 1):
        stage = item.get("status")
        if stage not in STAGES:
            continue
        why = item.get("url") or item.get("branch") or ""
        full = keys_in(f"{item.get('branch') or ''} {item.get('title') or ''}", known)
        full += [k for k in refs_keys(item.get("body"), known) if k not in full]
        for key in full:
            moved.append(advance(key, stage, cache, why))
        for key in part_of_keys(item.get("body"), known):
            if key not in full:
                moved.append(advance(key, "in progress" if stage == "done" else stage, cache, why))
    return [m for m in moved if m]


def git(cwd, *args):
    done = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def pr_item(cwd):
    done = subprocess.run(["gh", "pr", "view", "--json", "url,state,isDraft,title,body,headRefName"],
                          cwd=cwd, capture_output=True, text=True, timeout=30)
    if done.returncode != 0:
        return None
    pr = json.loads(done.stdout)
    status = {"MERGED": "done", "OPEN": "in progress" if pr.get("isDraft") else "in review"}.get(pr.get("state"))
    return status and {"branch": pr.get("headRefName"), "title": pr.get("title"), "body": pr.get("body"),
                       "url": pr.get("url"), "status": status}


def hook():
    payload = json.load(sys.stdin)
    cwd = payload.get("cwd") or "."
    if not token():
        return
    if payload.get("hook_event_name") == "PostToolUse":
        if not PR_COMMAND.search((payload.get("tool_input") or {}).get("command", "")):
            return
        item = pr_item(cwd)
    else:
        branch = git(cwd, "branch", "--show-current")
        item = KEY.search(branch) and {"branch": branch, "status": "in progress"}
    if item:
        cache = load_cache()
        try:
            apply([item], cache)
        finally:
            save_cache(cache)


def sync(path):
    items = json.loads(Path(path).read_text())
    cache = load_cache()
    try:
        for line in apply(items, cache):
            print(line)
    finally:
        save_cache(cache)


def all_tasks(project_key):
    tasks, cursor = [], None
    while True:
        query = {"project": project_key, "limit": 100, **({"cursor": cursor} if cursor else {})}
        reply = call("GET", "/tasks", query=query)
        tasks += reply.get("tasks", [])
        cursor = reply.get("nextCursor")
        if not cursor:
            return tasks


def find_sprint(name, project_key=None):
    keys = [project_key] if project_key else [p["key"] for p in call("GET", "/projects").get("projects", [])]
    found, seen = [], []
    for key in keys:
        p = project(key)
        for s in p.get("sprints", []):
            seen.append(f"{key}: {s['name']} ({s['state'].lower()})")
            if s["name"].strip().casefold() == name.strip().casefold() and s["state"] != "COMPLETED":
                found.append((p, s))
    if len(found) == 1:
        return found[0]
    if found:
        raise ApiError(f'sprint "{name}" is in several projects; add "project" to the plan: '
                       + ", ".join(p["key"] for p, _ in found))
    raise ApiError(f'no open sprint named "{name}". Sprints you can see:\n  ' + "\n  ".join(seen))


def check_plan(plan):
    problems = []
    if not plan.get("sprint"):
        problems.append('"sprint" is missing')
    for i, t in enumerate(plan.get("tasks") or [], 1):
        where = f"task {i} ({t.get('title', 'no title')})"
        if not (t.get("title") or "").strip():
            problems.append(f"{where}: no title")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", t.get("due") or ""):
            problems.append(f"{where}: due must be YYYY-MM-DD")
        if not t.get("labels"):
            problems.append(f"{where}: no labels")
        if t.get("importance", "HIGH") not in IMPORTANCE:
            problems.append(f"{where}: importance must be one of {', '.join(IMPORTANCE)}")
    if not plan.get("tasks"):
        problems.append('"tasks" is empty')
    if problems:
        raise ApiError("plan problems:\n  " + "\n  ".join(problems))


def create(path, dry_run):
    plan = json.loads(Path(path).read_text())
    check_plan(plan)
    cache = load_cache()
    mail = me(cache)
    proj, sprint = find_sprint(plan["sprint"], plan.get("project"))
    todo = next(s["name"] for s in proj["statuses"] if s["category"] == "TODO")
    have = {t["title"].strip().casefold(): t for t in all_tasks(proj["key"])
            if t.get("sprint") == sprint["name"] and not t.get("parent")}
    print(f"{proj['key']} · sprint \"{sprint['name']}\" ({sprint['state'].lower()}, "
          f"{sprint['startOn']} → {sprint['endOn']}){' · DRY RUN, nothing created' if dry_run else ''}")
    for t in plan["tasks"]:
        title, importance = t["title"].strip(), t.get("importance", "HIGH")
        late = "  ⚠ after the sprint ends" if t["due"] > sprint["endOn"] else ""
        subs = [s if isinstance(s, dict) else {"title": s} for s in t.get("subtasks", [])]
        if title.casefold() in have:
            old = have[title.casefold()]
            print(f"= {old['key']}  {title}  (already in the sprint, left as it is)  {old.get('url', '')}")
            continue
        if dry_run:
            print(f"+ {title}  due {t['due']}  {'/'.join(t['labels'])}  {importance}"
                  f"  → {t.get('assignee') or mail}{late}")
            for s in subs:
                print(f"    + {s['title']}")
            continue
        made = one(call("POST", "/tasks", {"project": proj["key"], "title": title, "status": todo,
                                           "assignee": t.get("assignee") or mail, "due": t["due"]}), "task")
        call("PATCH", f"/tasks/{made['key']}", {"description": t.get("description", ""), "labels": t["labels"],
                                                "importance": importance, "sprint": sprint["name"]})
        print(f"+ {made['key']}  {title}  due {t['due']}  {made.get('url', '')}{late}")
        for s in subs:
            sub = one(call("POST", "/tasks", {"project": proj["key"], "title": s["title"].strip(),
                                              "parent": made["key"],
                                              **({"assignee": s["assignee"]} if s.get("assignee") else {})}), "task")
            call("PATCH", f"/tasks/{sub['key']}", {"importance": s.get("importance", importance)})
            print(f"    + {sub['key']}  {s['title'].strip()}")
    save_cache(cache)


def list_sprint(name):
    proj, sprint = find_sprint(name)
    print(f"{proj['key']} · {sprint['name']} ({sprint['state'].lower()}, {sprint['startOn']} → {sprint['endOn']})")
    tasks = sorted((t for t in all_tasks(proj["key"]) if t.get("sprint") == sprint["name"]),
                   key=lambda t: int(t["key"].rsplit("-", 1)[1]))
    for t in tasks:
        indent = "    " if t.get("parent") else ""
        who = (t.get("assignee") or {}).get("name") or "-"
        print(f"{indent}{t['key']}  [{t['status']['name']}]  {t['title']}  due {t.get('due') or '-'}  {who}")


def list_sprints(project_key=None):
    keys = [project_key] if project_key else [p["key"] for p in call("GET", "/projects").get("projects", [])]
    for key in keys:
        p = project(key)
        print(f"{key}  {p['name']}")
        for s in p.get("sprints", []):
            print(f"    {s['name']}  ({s['state'].lower()}, {s['startOn']} → {s['endOn']})")


def set_status(key, status):
    call("PATCH", f"/tasks/{key}", {"status": status})
    cache = load_cache()  # forget what the hooks saw, so the task can move forward again from here
    cache["reached"].pop(key, None)
    cache["skip"].pop(key, None)
    save_cache(cache)
    log(f"{key}: set to {status} by hand")
    print(f"{key}: {status}")


def main(args):
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    command, rest = args[0], args[1:]
    if command == "hook":
        try:
            hook()
        except Exception as error:  # a hook must never break the Claude Code session
            log(f"hook failed: {error!r}")
        return 0
    if not token():
        print(f"No Task Manager key. Put yours in {HERE / 'tasks_key'} (Task Manager → API page).", file=sys.stderr)
        return 1
    try:
        if command == "create" and rest:
            create(rest[0], "--dry-run" in rest)
        elif command == "sync" and rest:
            sync(rest[0])
        elif command == "list" and rest:
            list_sprint(rest[0])
        elif command == "sprints":
            list_sprints(rest[0] if rest else None)
        elif command == "set" and len(rest) == 2:
            set_status(rest[0].upper(), rest[1])
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except ApiError as error:
        print(error, file=sys.stderr)
        if command == "sync":
            log(f"sync failed: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
