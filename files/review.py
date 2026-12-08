import datetime
import http.server
import json
import subprocess
import sys
import webbrowser
from pathlib import Path

here = Path(__file__).resolve().parent
today = sys.argv[1]
state = here / "state"
draft = state / f"draft-{today}.txt"
prs = state / f"draft-{today}.txt.json"
edited = state / f"edited-{today}"
sent = state / f"sent-{today}"
skipped = state / f"skipped-{today}"
deadline = datetime.datetime.now().replace(hour=17, minute=5, second=0)
env = {"REPORT_DATE": today, "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "HOME": str(Path.home())}


def run(mode):
    out = subprocess.run(["/bin/bash", str(here / "report.sh"), mode], env=env, capture_output=True, text=True)
    return (out.stdout + out.stderr).strip()


def pr_list():
    return prs.read_text() if prs.exists() else "[]"


def tm_changes():
    tm = Path.home() / ".claude/skills/task-sync/tm.py"
    out = subprocess.run(["/usr/bin/python3", str(tm), "today"], capture_output=True, text=True) if tm.exists() else None
    return out.stdout.strip() if out and out.returncode == 0 and out.stdout.strip() else "[]"


def save(text):
    draft.write_text(text.rstrip("\n") + "\n")
    edited.touch()


class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, body, kind="application/json"):
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/chat.js", "/review.js", "/tm.js"):
            return self.reply((here / self.path[1:]).read_text(), "text/javascript")
        page = (here / "review.html").read_text()
        page = page.replace("__DRAFT__", json.dumps(draft.read_text())).replace("__PRS__", pr_list().replace("</", "<\\/")).replace("__TM__", tm_changes().replace("</", "<\\/"))
        self.reply(page, "text/html")

    def do_POST(self):
        if self.headers.get("X-Report") != "1":
            return self.send_error(403)
        text = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        if self.path == "/save":
            save(text)
            msg = "Saved"
        elif self.path == "/send":
            save(text)
            msg = run("send")
        elif self.path == "/regen":
            msg = run("draft") or "Regenerated"
        elif self.path == "/skip":
            skipped.touch()
            msg = "Skipped for today"
        else:
            return self.send_error(404)
        done = sent.exists() or skipped.exists()
        self.reply(json.dumps({"msg": msg, "text": draft.read_text(), "prs": json.loads(pr_list()), "done": done}))

    def log_message(self, *args):
        pass


server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
server.timeout = 5
webbrowser.open(f"http://127.0.0.1:{server.server_port}/")
while datetime.datetime.now() < deadline and not (sent.exists() or skipped.exists()):
    server.handle_request()
