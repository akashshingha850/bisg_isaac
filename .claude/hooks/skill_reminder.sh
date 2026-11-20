#!/usr/bin/env bash
# PreToolUse hook (Edit|Write): backstop for the skills' own descriptions. Maps the edited file to the project skill
# that owns it; if that skill was not loaded yet in this session (no Skill call in the transcript), injects a reminder.
# File paths only: matching Bash command text misfires (a command that merely mentions "mavros"). Never blocks.
in=$(cat)
f=$(jq -r '.tool_input.file_path // empty' <<<"$in")
transcript=$(jq -r '.transcript_path // empty' <<<"$in")
[[ -n "$f" ]] || exit 0

skill=""   # first match wins: most specific first
case "$f" in
  */docs/interface-contract.md|*/check_contract*)                 skill=zed-contract ;;
  */docker/zed/*|*/zed_stack/*|*/docs/zed-*)                       skill=zed-sdk ;;
  */docker/sim/px4/*|*.params)                                     skill=px4-sitl ;;
  */docker/px4-bridge/*|*/docker/ros/mavros*|*/tests/mav_offboard*) skill=mavros-ops ;;
  */tests/*)                                                       skill=sim-regression ;;
  */gen_compose*|*/configs/*_iris_*)                               skill=swarm-spawn ;;
  */Dockerfile*|*/compose.yaml)                                    skill=docker-development ;;
  *.usd|*.usda|*.usdc|*/docker/sim/assets/*)                       skill=usd-pipeline ;;
  */docker/sim/*|*/docs/performance.md|*/docs/runbook-sim.md)       skill=sim-launch ;;
  */docker/ros/ros2_ws/*)                                          skill=ros2-engineering-skills ;;
esac
[[ -n "$skill" ]] || exit 0
[[ -f "$transcript" ]] && grep -q "\"skill\":\"$skill\"" "$transcript" && exit 0

jq -n --arg s "$skill" --arg f "$f" '{hookSpecificOutput: {hookEventName: "PreToolUse",
  additionalContext: ("Load skill `" + $s + "` (Skill tool) before editing " + $f + ": it holds the checklist for this area.")}}'
