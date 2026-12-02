# ADR-011 — zed-ros2-wrapper pinned to an upstream master commit, not a release tag

Status: accepted (2026-10-21); superseded 2026-12-02 by the release pin `v5.6.0` (update below)

## Context
The wrapper was pinned to the tag matching the SDK (`v${ZED_SDK}` = `v5.4.1`). In the sim it aborts with R9 (`can't compare times
with different time sources`, exit -6, the `zed` container then stays down: B18). The `terminate_bt` throw-site stack (2026-10-20)
is `ZedCamera::handleVideoDepthPublishing()`: its `rclcpp::Time pub_ts` is default-constructed (`RCL_SYSTEM_TIME`), `publishVideoDepth()`
leaves it unset when the SDK returns the same grab timestamp twice, and with `sensors.sensors_image_sync` on a non-ZED model
(the sim sets it: zed.yaml `sim:`) the comparison with `TIMEZERO_ROS` throws. The sim at ~0.5x real time repeats grabs often;
spatial mapping makes it worse (the crash came 2 s after mapping started). A wrapper bug, not an SDK one.
Upstream fixed it in PR #460 (`cd8bf73`, merged 2026-10-07 as `b19902d`, master = `v5.5.1-dev`). No release has it: `v5.5.0`
(2026-09-18) still has the bug.

## Decision
- Pin the wrapper to master **`b19902d`** with a new key `ZED_WRAPPER_REF` (config/bisg.conf pins block: a tag or a SHA), so the wrapper
  no longer follows `ZED_SDK`. `scripts/fetch_sources.sh` clones and checks out the SHA on branch `local`; the superproject's
  submodule commit is the real pin.
- Keep **ZED SDK 5.4.1** (base images, Jetson L4T r38.4, Isaac extension v5.2.1 unchanged). The wrapper builds against SDK >= 4.2;
  its SDK 5.5 / `zed_msgs` 5.5 features (`pose_confidence`, `depth_precision`, `compute_preference`, ...) are compiled out or ignored.
- No local patches: `b19902d` is unmodified upstream.

## Consequences
- What changed between `v5.4.1` and `b19902d` that touches us: the sensors thread reads the IMU independently of `grab()` (v5.5.0;
  "SVO and simulation are unchanged"), `/pose/status` `status` now carries the tracking state (it was always 0), new optional params
  with defaults (`sdk_timestamp_clock`, `depth.publish_depth_image`, ...), the `urdf` folder moved to `zed_description` (already
  used by `v5.4.1`'s launch; `ros-jazzy-zed-description` comes from rosdep). zed.yaml is re-validated against the new YAML by
  `./bisg zed plan`.
- Re-validated 2026-10-21 on Workstation A: `./bisg smoke` PASS; `tests/vio_flight.py --alt 1.2 --side -1.0` PASS (max error 1.9 / 3.5 / 2.2 cm);
  `tests/zed_depth_box.py` (`single_iris_vio`) PASS, front face −22.9 mm (−26 mm on v5.4.1); `./bisg zed test` OK; no R9 with spatial mapping on.
- The Jetson image (`docker/zed/build.sh jetson`) must be rebuilt from the same commit.
- Back to a tag when Stereolabs releases one containing `cd8bf73` (v5.5.1+); moving to SDK 5.5 is a separate decision.

**Amended 2026-10-23 — our fork, branch `local` (as Pegasus, ADR-010).** Local fixes to the wrapper are commits on
`github.com/akashshingha850/zed-ros2-wrapper` branch **`local`** = the upstream pin + our commits. It is the submodule URL
(`.gitmodules`, `branch = local`) and `ZED_WRAPPER_REPO`; upstream stays reachable as `ZED_WRAPPER_UPSTREAM` (remote `upstream`).
`ZED_WRAPPER_REF` is the SHA on `local`; every new commit is pushed to the fork before the superproject points at it. Pin now
**`60f78bd`** = `b19902d` + "Accept warning codes from enablePositionalTracking" (negative ERROR_CODEs are SDK warnings with tracking
running, e.g. SDK 5.4.1's SENSORS_DATA_REQUIRED for GEN_3 + IMU fusion on a source without a high-rate IMU; the wrapper treated them
as failure), the same commit as upstream PR #463. This replaces the 2026-10-22 patch-file mechanism (`docker/zed/patches/`, removed).
Fresh clones and Workstation B: `git pull && git submodule sync && git submodule update --init docker/zed/zed-ros2-wrapper`, then
`./bisg zed image` / `docker/zed/build.sh`. Once #463 (and #460) are in a release, go back to an upstream tag and drop the fork.

## Update 2026-12-02 — back to a release: `v5.6.0`
Release `v5.6.0` (2026-11-17, `1aa4249`) contains `cd8bf73` (R9) and PR #463 (`60f78bd`, positional tracking started with a warning
code). `ZED_WRAPPER_REF=v5.6.0`, submodule URL back to stereolabs (the fork is only for PRs). SDK stays 5.4.1 (the wrapper needs
>= 5.0.7); its SDK 5.6 features (motion prior, NEURAL_MAX, ...) stay unavailable. The upstream build script now starts from the
`devel` base (GL runtime added by its Dockerfile); `build.sh` still passes `--cuda 12.8`. New param `simulation.self_calib` (default
false) replaces `general.self_calib` in the sim: no effect for us, the SDK logs "Self Calibration Disabled" for the Isaac stream with
either wrapper. Re-validated on Workstation A (rollback image `bisg/zed:desktop-60f78bd`): `./bisg zed test` bridge + mosaic PASS;
smoke PASS; `vio_flight` PASS (2.5 / 2.2 / 8.1 cm); `./bisg vio check` 4 of 5 flights clean (`--reps 3` PASS, EKF2 horiz max
0.058-0.124 m; one earlier single flight FAIL on one SDK pose jump of 0.31 m); `zed_depth_box` -16.5..-37.6 mm depending on the sim
boot (old wrapper -21..-27 mm on another boot): the offset is fixed within a boot and moves between boots, not a wrapper effect.
After the merge into main (GEN_3 + streamed high-rate IMU, Manhattan compass, `EKF2_EV_CTRL 4`): smoke PASS; `vio_flight` PASS
(3.6 / 1.4 / 5.4 cm); `./bisg vio check --reps 3` PASS (EKF2 horiz max 0.049-0.070 m, latency +5 ms, scale 0.998/1.005;
/opt/docker-archive/vio_bench/20261202-091317-stallman2). `zed_depth_box` -22..-35 mm on one boot (flaky at the 30 mm limit, todo).
