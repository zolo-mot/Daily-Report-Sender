#!/bin/sh
set -eu
src="$(cd "$(dirname "$0")/files" && pwd)"
dst="$HOME/.config/daily-report"
for cmd in gh jq curl claude /usr/bin/python3; do command -v "$cmd" >/dev/null || { echo "missing: $cmd (brew install gh jq)"; exit 1; }; done
gh auth status >/dev/null 2>&1 || { echo "run: gh auth login"; exit 1; }
mkdir -p "$dst/state"
cp "$src/report.sh" "$src/review.py" "$src/review.html" "$src/chat.js" "$src/review.js" "$src/prompt.txt" "$src/local.sh" "$src/polish.sh" "$src/times.py" "$src/tasks.py" "$dst/" && chmod 700 "$dst/report.sh" "$dst/tasks.py"
printf '%s\n' "${src%/files}" > "$dst/repo"
if [ -f "$dst/projects.json" ]; then
  jq -s '.[0] * .[1]' "$src/projects.json" "$dst/projects.json" > "$dst/projects.json.new" && mv "$dst/projects.json.new" "$dst/projects.json"
  echo "kept your project names, added new ones"
else
  cp "$src/projects.json" "$dst/"
fi
if [ ! -s "$dst/webhook" ]; then
  printf "Google Chat webhook URL: " && read -r url
  printf '%s\n' "$url" > "$dst/webhook" && chmod 600 "$dst/webhook"
fi
if [ ! -f "$dst/name" ]; then
  printf "Your name for the report header, e.g. Zolo: " && read -r who
  printf '%s\n' "$who" > "$dst/name"
fi
if [ ! -f "$dst/tasks_key" ]; then
  printf "Task Manager API key (Task Manager → API page, Read and write; Enter to skip): " && read -r key
  printf '%s' "$key" > "$dst/tasks_key" && chmod 600 "$dst/tasks_key"
fi
mkdir -p "$HOME/.claude/skills/sprint-tasks"
cp "$src/skills/sprint-tasks/SKILL.md" "$HOME/.claude/skills/sprint-tasks/"

[ -d /Applications/Obsidian.app ] || brew install --cask obsidian || { echo "install Obsidian from obsidian.md, then rerun"; exit 1; }
vault="$HOME/Documents/Obsidian Vault"
mkdir -p "$vault/Claude/Sessions" "$vault/Claude/Daily" "$vault/Claude/Templates" "$vault/Claude/Bases"
[ -f "$vault/Claude/Templates/Daily.md" ] || cp "$src/vault/Daily.md" "$vault/Claude/Templates/"
[ -f "$vault/Claude/Bases/Sessions.base" ] || cp "$src/vault/Sessions.base" "$vault/Claude/Bases/"
cp "$src/vault/vault_context.py" "$src/vault/vault_digest.py" "$HOME/.claude/" && chmod 755 "$HOME/.claude/vault_context.py"
settings="$HOME/.claude/settings.json"
[ -f "$settings" ] || echo '{}' > "$settings"
cp "$settings" "$dst/state/settings.json.bak"
jq --arg c '~/.claude/vault_context.py 2>/dev/null || true' --arg t '/usr/bin/python3 ~/.config/daily-report/tasks.py hook 2>/dev/null || true' '
  def hook($ev; $c; $extra; $group): if [.hooks[$ev][]?.hooks[]?.command] | index($c) then .
    else .hooks[$ev] += [$group + {hooks: [{type: "command", command: $c, timeout: 30} + $extra]}] end;
  hook("SessionStart"; $c; {}; {}) | hook("Stop"; $c; {async: true}; {}) | hook("SessionEnd"; $c; {}; {})
  | hook("PreCompact"; $c; {}; {}) | hook("PostCompact"; $c; {}; {})
  | hook("Stop"; $t; {async: true}; {}) | hook("PostToolUse"; $t; {async: true}; {matcher: "Bash"})' \
  "$dst/state/settings.json.bak" > "$settings"
open "obsidian://open?path=$(jq -rn --arg p "$vault" '$p | @uri')" || true

job() {
  label="com.$USER.daily-pr-$1" plist="$HOME/Library/LaunchAgents/com.$USER.daily-pr-$1.plist"
  cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$dst/report.sh</string><string>$2</string></array>
  $3
  <key>StandardOutPath</key><string>$dst/$1.log</string>
  <key>StandardErrorPath</key><string>$dst/$1.log</string>
</dict></plist>
PLIST
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist"
}
days=""
for wd in 1 2 3 4 5; do days="$days<dict><key>Weekday</key><integer>$wd</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>40</integer></dict>"; done
job review review "<key>StartCalendarInterval</key><array>$days</array>"
job report auto "<key>StartInterval</key><integer>600</integer>"
echo "installed. Preview today's report: $dst/report.sh --dry-run"
