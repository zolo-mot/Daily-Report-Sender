#!/bin/bash
set -euo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
dir="$(cd "$(dirname "$0")" && pwd)"
gha() { local i; for i in 1 2 3; do gh api "$@" && return 0; [ "$i" = 3 ] || sleep 3; done; return 1; }
. "$dir/local.sh"
. "$dir/polish.sh"
mode=${1:-send}
trap 's=$?; [ $s = 0 ] || osascript -e "display notification \"$mode failed (exit $s), see the logs in $dir\" with title \"Daily report\"" >/dev/null 2>&1 || true' EXIT
today=${REPORT_DATE:-$(date +%Y-%m-%d)}
prev=$today
while prev=$(date -j -v-1d -f %Y-%m-%d "$prev" +%Y-%m-%d); [ "$(date -j -f %Y-%m-%d "$prev" +%u)" -gt 5 ]; do :; done
if [ "$mode" = update ]; then
  repo=$(cat "$dir/repo")
  git -C "$repo" pull --ff-only
  exec sh "$repo/install.sh"
fi
if [ "$mode" = auto ]; then
  [ -e "$dir/state/sent-$prev" ] || [ -e "$dir/state/skipped-$prev" ] || REPORT_DATE=$prev /bin/bash "$0" send || true
  [ "$(date +%u)" -gt 5 ] || [ "$(date +%H%M)" -lt 1700 ] || [ -e "$dir/state/sent-$today" ] || [ -e "$dir/state/skipped-$today" ] || /bin/bash "$0" send || true
  exit 0
fi
read -r me gh_name < <(gha user --jq '"\(.login) \(.name // "")"')
[ -n "$me" ] || { echo "GitHub login failed, run: gh auth login" >&2; exit 1; }
name=$(cat "$dir/name" 2>/dev/null || true)
name=${name:-${gh_name:-$me}}
header="$(date -j -f %Y-%m-%d "$today" +%m.%d) Report${name:+ ($name)}:"
since=$(date -j -f "%Y-%m-%d %H:%M:%S" "$prev 17:00:00" +%s)
until=$(date -j -f "%Y-%m-%d %H:%M:%S" "$today 17:00:00" +%s)
mkdir -p "$dir/state"
find "$dir/state" -type f -mtime +7 -delete
draft="$dir/state/draft-$today.txt"
edited="$dir/state/edited-$today"
sent="$dir/state/sent-$today"
skipped="$dir/state/skipped-$today"

prs() {
  { for who in author assignee; do gha -X GET search/issues \
    -f q="$who:$me type:pr updated:>=${prev}T17:00:00+08:00" -f per_page=100 \
    --jq ".items[]
      | (.pull_request.merged_at // null | if . then fromdateiso8601 else null end) as \$m
      | select((.created_at | fromdateiso8601) < $until)
      | select(.state == \"open\" or (\$m != null and \$m >= $since))
      | {repo: (.repository_url | sub(\".*/\"; \"\")), url: .html_url, title: (.title | rtrimstr(\" \")), body: ((.body // \"\")[:1500]),
         status: (if \$m != null and \$m < $until then \"done\" elif .draft then \"in progress\" else \"in review\" end)}" || exit 1; done |
    jq -s 'unique_by(.url)' | worked && branches && local_work; } |
    jq -s --slurpfile names "$dir/projects.json" 'group_by([.repo, (.branch // .url)])
      | map(map(select(.local | not)) as $gh | (map(select(.local)) | first) as $lo
        | if $lo == null then $gh[] elif $gh == [] then $lo
          else ($gh[0] + {commits: ($gh[0].commits + $lo.commits), files: ($gh[0].files + $lo.files | unique), uncommitted: $lo.uncommitted}), $gh[1:][] end)
      | map(select(.status == "done" or (.commits | length) > 0 or .uncommitted))
      | map(.project = ($names[0][.repo] // .repo))
      | sort_by(.project, {"done": 0, "in review": 1, "in progress": 2}[.status])'
}

branches() {
  gha graphql -f q="is:issue is:open involves:$me" -f since="${prev}T17:00:00+08:00" -f query='
    query($q: String!, $since: GitTimestamp!) { search(type: ISSUE, query: $q, first: 100) { nodes { ... on Issue {
      url title body repository { name }
      linkedBranches(first: 5) { nodes { ref { name
        associatedPullRequests(states: [OPEN, MERGED]) { totalCount }
        target { ... on Commit { history(since: $since, first: 50) { nodes {
          committedDate messageHeadline author { user { login } } committer { user { login } } } } } } } } } } } } }' \
    --jq ".data.search.nodes[] | . as \$i | .linkedBranches.nodes[]?.ref
      | select(. != null and .associatedPullRequests.totalCount == 0)
      | [.target.history.nodes[]
        | select(.author.user.login == \"$me\" or .committer.user.login == \"$me\")
        | select((.committedDate | fromdateiso8601) as \$d | \$d >= $since and \$d < $until)
        | .messageHeadline | select(startswith(\"Merge \") | not)] as \$c
      | select(\$c | length > 0)
      | {repo: \$i.repository.name, url: \$i.url, title: \$i.title, body: ((\$i.body // \"\")[:1500]), status: \"in progress\", commits: \$c, branch: .name}"
}

worked() {
  local pr o r n
  jq -c '.[]' | while read -r pr; do
    read -r o r n < <(jq -r '.url | capture("github.com/(?<o>[^/]+)/(?<r>[^/]+)/pull/(?<n>[0-9]+)") | "\(.o) \(.r) \(.n)"' <<<"$pr")
    gha graphql -f o="$o" -f r="$r" -F n="$n" -f query='
      query($o: String!, $r: String!, $n: Int!) { repository(owner: $o, name: $r) { pullRequest(number: $n) {
        headRefName additions deletions files(first: 100) { nodes { path } }
        closingIssuesReferences(first: 3) { nodes { title body } }
        commits(first: 100) { nodes { commit { committedDate messageHeadline
          author { user { login } } committer { user { login } } } } } } } }' \
      --jq '.data.repository.pullRequest' |
    jq -c --argjson pr "$pr" --arg me "$me" '[.commits.nodes[].commit | select(.messageHeadline | startswith("Merge ") | not)] as $all
      | $pr + {commits: [$all[] | select(.author.user.login == $me or .committer.user.login == $me)
          | select((.committedDate | fromdateiso8601) as $d | $d >= '"$since"' and $d < '"$until"') | .messageHeadline],
        issues: [.closingIssuesReferences.nodes[] | {title, body: ((.body // "")[:600])}],
        files: [.files.nodes[].path], size: "+\(.additions) -\(.deletions)", branch: .headRefName}' || exit 1
  done
}

timed() {
  jq --argjson w "$(/usr/bin/python3 "$dir/times.py" "$dir/sessions" "$since" "$until" 2>/dev/null || echo '{}')" \
    'map(. + {hours: $w["\(.repo)/\(.branch)"]})' <<<"$1"
}

build() {
  local json items
  json=$(prs) || { echo "$today: GitHub lookup failed" >&2; exit 1; }
  json=$(timed "$json")
  if [ "$json" = "[]" ]; then
    echo '[]' > "$draft.json" && printf '%s\n\n' "$header" > "$draft" && rm -f "$edited"
    return 1
  fi
  items=$(polish "$json") || items=$(jq -c 'map({summary: .title, details: ((.commits - [.title])
    + if .uncommitted then ["Not committed yet: " + (.files[:4] | join(", "))] else [] end)})' <<<"$json")
  jq --argjson items "$items" '[., $items] | transpose | map(.[0] + {summary: .[1].summary, details: (.[1].details[:3] | map(tostring))}
      | .line = "- \(.summary) (\(.status))\(if .hours then " · \(.hours)h" else "" end)" + (.details | map("\n    – " + .) | join("")))' <<<"$json" > "$draft.json"
  printf '%s\n\n%s\n' "$header" "$(jq -r 'group_by(.project) | map("*\(.[0].project)*\n" + (map(.line) | join("\n"))) | join("\n\n")' "$draft.json")" > "$draft"
  rm -f "$edited"
}

sync_tasks() {
  [ -s "$dir/tasks_key" ] && [ -s "$draft.json" ] || return 0
  /usr/bin/python3 "$dir/tasks.py" sync "$draft.json" || echo "$today: task status sync failed, see tasks.log" >&2
}

case "$mode" in
  --dry-run)
    draft=$(mktemp) && edited="$draft.edited"
    build || { echo "$today: no PRs"; exit 0; }
    cat "$draft"
    rm -f "$draft" "$draft.json" ;;
  draft)
    build || echo "$today: no PRs"
    sync_tasks ;;
  review)
    [ -e "$sent" ] || [ -e "$skipped" ] && exit 0
    [ -e "$edited" ] || build || echo "$today: no PRs, opening an empty draft"
    sync_tasks
    /usr/bin/python3 "$dir/review.py" "$today" ;;
  send)
    [ -e "$sent" ] && { echo "$today: already sent"; exit 0; }
    [ -e "$skipped" ] && { echo "$today: skipped"; exit 0; }
    [ -e "$edited" ] || build || { echo "$today: no PRs, nothing sent"; touch "$skipped"; exit 0; }
    sync_tasks
    jq -n --rawfile text "$draft" '{text: ($text | rtrimstr("\n"))}' |
      curl -fsS -X POST -H 'Content-Type: application/json; charset=UTF-8' -d @- "$(cat "$dir/webhook")" >/dev/null
    touch "$sent"
    note="$HOME/Documents/Obsidian Vault/Claude/Daily/$today.md"
    [ -d "${note%/*}" ] && { [ -e "$note" ] || cat "${note%/Daily/*}/Templates/Daily.md" > "$note"; printf '\n## PR report\n\n%s\n' "$(cat "$draft")" >> "$note"; } || true
    echo "$today: sent" ;;
esac
