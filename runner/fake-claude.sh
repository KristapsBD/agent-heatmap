#!/bin/sh
# Stands in for Claude Code in a dry run. Asks a question first, then "finishes" with either no
# change or the original solution. Uses no tokens.
n=$(cat /tmp/fake-turn 2>/dev/null || echo 0)
n=$((n + 1))
echo $n > /tmp/fake-turn
for last; do :; done
printf '%s' "$last" > "/tmp/fake-prompt-$n.txt"
say() { printf '{"type":"result","subtype":"success","is_error":false,"session_id":"dry-run","total_cost_usd":0,"num_turns":%s,"result":"%s"}\n' "$n" "$1"; }
case "$n:$last" in
  1:*) say '❓ **Q1** - Shall I start?' ;;
  *"I'll start that with my next message"*) say 'Agreed.' ;;
  *)
    if [ -f /tmp/original.tar ]; then
      tar -x -C /repo -f /tmp/original.tar
      (cd /repo/apps/api && node_modules/.bin/prisma generate >/dev/null 2>&1)
    fi
    say 'All done.\n\nTASK DONE'
    ;;
esac
