#!/bin/sh
set -eu
src="$(cd "$(dirname "$0")/files" && pwd)"
dst="$HOME/.config/daily-report"
for cmd in gh jq curl claude /usr/bin/python3; do command -v "$cmd" >/dev/null || { echo "missing: $cmd (brew install gh jq)"; exit 1; }; done
gh auth status >/dev/null 2>&1 || { echo "run: gh auth login"; exit 1; }
mkdir -p "$dst/state"
cp "$src/report.sh" "$src/review.py" "$src/review.html" "$src/chat.js" "$src/review.js" "$src/tm.js" "$src/prompt.txt" "$src/local.sh" "$src/polish.sh" "$src/times.py" "$dst/" && chmod 700 "$dst/report.sh"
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

[ -d /Applications/Obsidian.app ] || brew install --cask obsidian || { echo "install Obsidian from obsidian.md, then rerun"; exit 1; }
vault="$HOME/Documents/Obsidian Vault"
mkdir -p "$vault/Claude/Sessions" "$vault/Claude/Daily" "$vault/Claude/Templates" "$vault/Claude/Bases"
[ -f "$vault/Claude/Templates/Daily.md" ] || cp "$src/vault/Daily.md" "$vault/Claude/Templates/"
[ -f "$vault/Claude/Bases/Sessions.base" ] || cp "$src/vault/Sessions.base" "$vault/Claude/Bases/"
cp "$src/vault/vault_context.py" "$src/vault/vault_digest.py" "$HOME/.claude/" && chmod 755 "$HOME/.claude/vault_context.py"
settings="$HOME/.claude/settings.json"
[ -f "$settings" ] || echo '{}' > "$settings"
cp "$settings" "$dst/state/settings.json.bak"
jq --arg c '~/.claude/vault_context.py 2>/dev/null || true' '
  def hook($ev; $extra): if [.hooks[$ev][]?.hooks[]?.command] | index($c) then .
    else .hooks[$ev] += [{hooks: [{type: "command", command: $c, timeout: 30} + $extra]}] end;
  hook("SessionStart"; {}) | hook("Stop"; {async: true}) | hook("SessionEnd"; {}) | hook("PreCompact"; {}) | hook("PostCompact"; {})' \
  "$dst/state/settings.json.bak" > "$settings"
lib="${LIBRARY:-$HOME/Documents/library}/skills"
[ -L "$HOME/.claude/skills/task-sync" ] && lib=$(dirname "$(readlink "$HOME/.claude/skills/task-sync")")
if [ -f "$lib/task-sync/tm.py" ]; then
  [ -L "$HOME/.claude/skills/task" ] && rm "$HOME/.claude/skills/task"
  mkdir -p "$HOME/.config/task-manager" "$HOME/.claude/skills" && cp "$lib"/task-sync/*.py "$HOME/.config/task-manager/"
  for s in task-sync fe-pr; do [ -e "$HOME/.claude/skills/$s" ] || ln -s "$lib/$s" "$HOME/.claude/skills/$s"; done
  security find-generic-password -s tasks-otmops -w >/dev/null 2>&1 || {
    printf "Task Manager API key (Read and write, from its API page; Enter to skip): " && read -rs tk && echo
    [ -z "$tk" ] || security add-generic-password -s tasks-otmops -a "$USER" -w "$tk"
  }
  tm='/usr/bin/python3 ~/.claude/skills/task-sync/tm.py hook'
  jq --arg t "$tm" --arg p "$tm prompt 2>/dev/null || true" --arg s "$tm session 2>/dev/null || true" --arg r "$tm pr 2>/dev/null || true" '
    def add($ev; $m; $c; $x): if [.hooks[$ev][]?.hooks[]?.command] | index($c) then .
      else .hooks[$ev] += [$m + {hooks: [{type: "command", command: $c} + $x]}] end;
    def stale: any(.hooks[]?.command // ""; test("/tm[.]py hook") and (startswith($t) | not));
    .hooks |= with_entries(.value |= map(select(stale | not))) |
    add("SessionStart"; {}; $s; {timeout: 5}) | add("UserPromptSubmit"; {}; $p; {timeout: 5}) | add("PostToolUse"; {matcher: "Bash"}; $r; {timeout: 20, async: true})' \
    "$settings" > "$settings.new" && mv "$settings.new" "$settings"
else
  echo "Task Manager skipped: no task-sync skill in $lib. Pull the library, or point to your clone: LIBRARY=<path> ~/.config/daily-report/report.sh update"
fi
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
