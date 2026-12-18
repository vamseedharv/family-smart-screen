#!/usr/bin/env bash
# TeammateIdle hook: a gentle nudge before a teammate goes idle.
# It never blocks (exit 0). It reminds the agent of the team protocol via stdout context.
cat >/dev/null 2>&1
echo "Before going idle: (1) mark finished tasks completed, (2) send the lead a DONE handoff message, (3) claim the next unblocked task you own if one exists."
exit 0
