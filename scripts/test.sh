#!/usr/bin/env bash
# Tests that need no sim, no camera, no PX4. Usually called as ./bisg test.
#
#   test.sh          host unit tests + the two stages that run in the bisg/zed image
#   test.sh host     host unit tests only (seconds, no containers)
#
# Full output of each stage: logs/test/<stage>.log (latest run of that stage). A failing stage also prints its failures here.
set -euo pipefail
. "$(dirname "$0")/_common.sh"

case "${1:-all}" in host|all) mode=${1:-all};; *) die "usage: ./bisg test [host]";; esac
d="$ROOT/logs/test"; mkdir -p "$d"
rc=0

stage(){                                   # stage NAME CMD...
  local name=$1 log="$d/$1.log" sum; shift
  if "$@" >"$log" 2>&1; then
    sum=$(grep -E '^(Ran |OK|PASS)' "$log" | tr '\n' ' ' || true); ok "$name  $sum"
  else
    rc=1; fail "$name  (full log: $log)"
    grep -E '^ +FAIL ' "$log" || true      # failed checks of zed_bridge_fake.py
    sed -n '/^======/,$p' "$log" | grep . || tail -n 40 "$log"
  fi
}
in_zed(){ timeout 600 docker run --rm --pull never -v "$ROOT":/workspace:ro -e PYTHONPATH=/workspace/docker/zed "$@"; }

stage host env PYTHONPATH="$ROOT/docker/zed" timeout 600 python3 -m unittest discover -v -s "$ROOT/tests/unit"
if [[ $mode == all ]]; then
  # the tests the host skips: OpenCV and rclpy live in the image
  stage image in_zed --entrypoint bash "bisg/zed:${ZED_VARIANT}" -c \
    'source /opt/ros/jazzy/setup.bash; cd /workspace && python3 -m unittest -v tests.unit.test_mosaic tests.unit.test_compass_compare'
  stage bridge in_zed --network host --ipc host -e ROS_DOMAIN_ID=77 --entrypoint bash "bisg/zed:${ZED_VARIANT}" -c \
    'source /opt/ros/jazzy/setup.bash; cd /workspace && python3 tests/zed_bridge_fake.py'
fi
exit $rc
