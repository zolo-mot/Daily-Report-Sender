#!/usr/bin/python3
import os
import sys
import tempfile
from pathlib import Path

os.environ["REPORT_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).parent))
import tasks

known = ["MFTT", "RISK1"]
assert tasks.keys_in("feat/MFTT-37-activation-api", known) == ["MFTT-37"]
assert tasks.keys_in("feat/mftt-37-activation", known) == ["MFTT-37"]
assert tasks.keys_in("feat/deposit-bonus-2027", known) == []
assert tasks.keys_in("MFTT-34, MFTT-36: account + pending", known) == ["MFTT-34", "MFTT-36"]
assert tasks.keys_in("XMFTT-3 MFTT-345", known) == ["MFTT-345"]
assert tasks.part_of_keys("Adds the lot repo.\n\nPart of MFTT-38", known) == ["MFTT-38"]
assert tasks.part_of_keys("Part of: MFTT-38, MFTT-40 and RISK1-2", known) == ["MFTT-38", "MFTT-40", "RISK1-2"]
assert tasks.part_of_keys("Closes MFTT-38", known) == []
assert tasks.part_of_keys("Data: new table.\nPart-of: MFTT-38", known) == ["MFTT-38"]
pr_body = "Customers can activate.\n\n- client: grant\n\nData: grants table\nRefs: MFTT-37, MFTT-36"
assert tasks.refs_keys(pr_body, known) == ["MFTT-37", "MFTT-36"]
assert tasks.refs_keys("This refs: nothing. Prefers: MFTT-1", known) == []
assert tasks.refs_keys("Closes #21", known) == []

board = [{"name": "To do", "category": "TODO"}, {"name": "In progress", "category": "IN_PROGRESS"},
         {"name": "In review", "category": "IN_PROGRESS"}, {"name": "Done", "category": "DONE"}]
assert tasks.target_status(board, "in progress") == "In progress"
assert tasks.target_status(board, "in review") == "In review"
assert tasks.target_status(board, "done") == "Done"
no_review = [s for s in board if s["name"] != "In review"]
assert tasks.target_status(no_review, "in review") == "In progress"
assert tasks.rank(board, "Done") > tasks.rank(board, "In review") > tasks.rank(board, "In progress") > tasks.rank(board, "To do")

# advance: forward only, others' tasks untouched, one PATCH per move
calls = []
state = {"MFTT-1": "To do", "MFTT-2": "In review", "MFTT-3": "To do", "MFTT-4": "Done"}
owner = {"MFTT-3": "someone@x.com"}


def fake_call(method, path, body=None, query=None):
    calls.append((method, path, body))
    key = path.rsplit("/", 1)[1]
    if path == "/projects":
        return {"projects": [{"key": "MFTT"}]}
    if method == "GET" and path.startswith("/tasks/"):
        return {"key": key, "project": {"key": "MFTT"}, "status": {"name": state[key]},
                "assignee": {"email": owner.get(key, "me@x.com")}}
    if method == "PATCH":
        state[key] = body["status"]
        return {}
    raise AssertionError(path)


tasks.call = fake_call
cache = {"day": "x", "reached": {}, "skip": {}, "statuses": {"MFTT": board}, "me": "me@x.com"}
items = [{"branch": "feat/MFTT-1-x", "title": "MFTT-2: y", "status": "in progress"},
         {"branch": "feat/MFTT-3-z", "status": "done"},
         {"branch": "feat/MFTT-4-w", "status": "in review"},
         {"branch": "feat/other", "title": "Lots repo", "body": "Part of MFTT-1", "status": "done"}]
moved = tasks.apply(items, cache)
assert moved == ["MFTT-1: To do → In progress"], moved
assert state == {"MFTT-1": "In progress", "MFTT-2": "In review", "MFTT-3": "To do", "MFTT-4": "Done"}, state
assert "MFTT-3" in cache["skip"]
before = len(calls)
assert tasks.apply([{"branch": "feat/MFTT-1-x", "status": "in progress"}], cache) == []
assert len(calls) == before, "a stage already reached must not call the API again"
assert tasks.apply([{"branch": "feat/MFTT-1-x", "status": "done", "url": "u"}], cache) == ["MFTT-1: In progress → Done"]

# /pr skill style: title has no key, "Refs:" footer does; a "Part-of:" PR never closes its task
state.update({"MFTT-5": "To do", "MFTT-6": "To do"})
moved = tasks.apply([{"branch": "feat/client-grant", "title": "feat(client-deposit-bonus): add grant",
                      "body": "Why.\n\nRefs: MFTT-5", "status": "in review"},
                     {"branch": "feat/lot-repo", "title": "feat(schemas): add lot repo",
                      "body": "Why.\n\nPart-of: MFTT-6", "status": "done"}], cache)
assert sorted(moved) == ["MFTT-5: To do → In review", "MFTT-6: To do → In progress"], moved

try:
    tasks.check_plan({"sprint": "S", "tasks": [{"title": "A", "due": "12/07", "labels": [], "importance": "TOP"}]})
    raise AssertionError("bad plan passed")
except tasks.ApiError as error:
    assert "YYYY-MM-DD" in str(error) and "no labels" in str(error) and "importance" in str(error)
tasks.check_plan({"sprint": "S", "tasks": [{"title": "A", "due": "2026-12-07", "labels": ["BE"]}]})
print("ok")
