# bisg_isaac — project instructions for Claude Code

Isaac Sim 6.0 + Pegasus + PX4 digital twin of a Jetson Orin NX / Pixracer / ZED Mini drone (swarm later), ROS 2 Jazzy in containers + MAVROS, Docker-first.
Read `docs/plan.md` for architecture, `docs/todo.md` for what is in progress. Update `docs/todo.md` when you finish work.

## Skills first
The project skills in `.claude/skills/` hold the working knowledge (commands, gotchas, gates, measured numbers); this file
holds only the rules. **Load the matching skill before acting**, also for questions and checks, not just edits.
A PreToolUse hook (`.claude/hooks/skill_reminder.sh`) reminds you on Edit/Write when you skipped it.

| Task | Skill |
|---|---|
| run/stop/diagnose the sim, sim speed (RTF), world/scenario/spawn, `docker/sim/` | `sim-launch` (+ `profile-isaac-sim` for Tracy/Kit profiling) |
| PX4 params, EKF2, GPS-denied, arming/mode refused, PX4 not connecting | `px4-sitl` |
| MAVROS / PX4 bridge, OFFBOARD, setpoints, odometry, timesync | `mavros-ops` |
| anything ZED: `zed.yaml`, SDK/wrapper, bridge, QGC video, ZED performance | `zed-sdk` |
| add/rename a topic or frame, contract check | `zed-contract` (+ `isaac-camera` for Isaac camera prims) |
| run/add/interpret tests, gates after a change | `sim-regression` (+ `statistical-analyst` for "is this difference real") |
| Jetson, Pixracer, bench, flight logs | `jetson-deploy` |
| more drones / swarm (Phase 6 only) | `swarm-spawn` |
| Dockerfile / compose edits | `docker-development` (ADR-002 wins over its generic hardening advice) |
| rclpy/rclcpp, launch, QoS, tf2 code or review | `ros2-engineering-skills` |
| 5.1-era API, deprecated `isaacsim.*` calls (M12) | `isaac-sim-migration` |
| USD structure / assets / slow stage | `usd-composition-architecture`, `usd-pipeline`, `omniverse-usd-performance-tuning` |
| installing any new skill | `skill-security-auditor` first |

NVIDIA skills are written for Isaac 6.2: our 6.0 rules win. `docs/skills.md` lists them all.

## Ground rules
- **Fresh start**: no code from `~/isaacsim` or `~/swarm_ws` (abandoned attempts); ideas may be re-implemented, files are not copied.
- Build **phase by phase** (`docs/roadmap.md`); no later phase unless asked, no scope widening. Order: single-drone twin → assets → one real drone → swarm (Phase 6).
- Sim and hardware obey `docs/interface-contract.md`. A new topic, frame or namespace is added there first.
- PX4 <-> ROS 2 bridge is **MAVROS** (ADR-001), one compose service `px4-bridge`, `PX4_BRIDGE` in `config/bisg.conf` (`docs/px4-bridge.md`; skill `mavros-ops`).
- Every runtime component has a Dockerfile / compose service (ADR-002). **One `docker/compose.yaml`** for the x86_64 workstation and the arm64 Jetson (profiles `sim`/`sim-headless`/`zed` workstation-only, `drone` = real drone, `ros`/`tools` both; only per-arch difference: `ZED_VARIANT`). Each image's config lives in its folder. Host installs are for debugging only.
- Version pins live in `docs/plan.md` §4, applied from the pins block of `config/bisg.conf`. Change a pin only with an ADR update. Never `git submodule update --remote` in `docker/sim/PegasusSimulator` or `docker/zed/zed-ros2-wrapper` without checking the pin.
- Settings layering (`docs/configuration.md`): `config/bisg.conf` = every project default (topic blocks); `docker/zed/zed.yaml` = everything the ZED does (ADR-008); `docker/.env` = this machine only; scenario YAML = world/vehicle content. A new knob goes in the matching block + `conf_default` in `scripts/_common.sh`, never hard-coded. One key lives in exactly one place.
- `SIM_VIEW` alone decides window + remote view (`gui|headless|web|webrtc|both|auto`, `+`-combined; `./bisg up <value>` per run). `web` survives a tunnel, `webrtc` needs UDP 47998 (LAN/Tailscale; `docs/remote-access.md`).
- Remote access from another network = the `tailscale` compose service (ADR-009; `./bisg tailscale up|login|status|down`; login only in a browser via `./bisg tailscale login`, **never auth keys**). `TAILSCALE_WITH_SIM=1` makes it follow the sim. Tunnels carry only `web`, never WebRTC. No ZeroTier.
- Containers are ROS 2 **Jazzy** (ADR-005), Ubuntu 24.04. Host ROS is optional, debug only (`scripts/install_host_ros.sh`); never make a script depend on it.
- **Isaac Sim 6.0** (since 2026-10-02; rollback tag `isaac-5.1-baseline`, local only, never pushed; gotchas `docs/migration-errors.md`). Pegasus = our fork `akashshingha850/PegasusSimulator` branch `local` at `e51b9a3` (PR #144 + local commits + upstream main; ADR-010: push a local commit to the fork before pinning it), PX4 v1.17.0, Python 3.12. The 5.1 APIs are gone (`omni.isaac.core`, `World`, `dynamic_control`, `isaacsim.core.api`/`core.utils`): use `SimulationManager` / `RenderingManager`, `isaacsim.core.experimental.*`, `isaacsim.sensors.experimental.physics`; launcher loop `simulation_app.update()`.
- **ZED**: `docker/zed/zed.yaml` is the only ZED config — never hard-code wrapper params elsewhere. The real ZED SDK runs on the sim's ZED Mini twin (no emulated rig), same image and compose file for sim and drone. Wrapper pinned to release `v5.6.0` (ADR-011). Details: skill `zed-sdk`.
- The sim default is the **Warehouse, GPS-denied** (`docker/sim/sim.yaml`); `docker/sim/outdoor.yaml` = Rivermark outdoor (opt-in). Without GPS, tests take off and land in OFFBOARD (skills `px4-sitl`, `mavros-ops`).
- **Gates**: before trusting a sim run after any pin/API change run the three gates; after a ZED-stack change `./bisg zed test`; after an EKF2 / ZED-calibration change `./bisg vio check`. Commands and pass values: skill `sim-regression`. Sim runs at ~0.4-0.7x real time: time-based margins must allow for it.
- Use `timeout` and `PYTHONUNBUFFERED=1` when driving the sim from scripts; prefer headless for tests.
- Debug recording: `./bisg bag` (`docker/ros/bag.yaml` profiles, bags in `BAG_DIR`). Never put raw image/depth topics in a default profile (3.7 MB a frame).
- Finished experiments and superseded docs live in `archive/`; raw run logs in `~/bisg-archive/` (outside the repo).

## Host facts (two workstations)
The project must run unchanged on both; anything machine-specific goes in `docker/.env` (git-ignored), never in `config/bisg.conf` or a script. Check which box you are on with `hostname` / `nvidia-smi` before trusting a path or GPU figure below.

**Workstation A — user `bisg`, 1x RTX 4500 Ada**
- Ubuntu 24.04.5 LTS, RTX 4500 Ada 24 GB, NVIDIA driver **580.178.04**, Docker 29.1.3, 125 GB RAM, 24 cores.
- **Docker's data-root is `/opt/docker-data`** (moved 2026-10-03, `/` is only 140 GB; `/etc/docker/daemon.json`). `./bisg check` prints the root and its free space.
- Bulk storage is `/opt` (1.9 TB) — **not** `/media/ubuntu/ssd`, which does not exist here. `ARCHIVE_DIR` and large-artifact paths point under `/opt` (in `docker/.env`).
- Isaac Sim 6.0: ~30 s to `sim ready` warm, ~190 s on the first boot or after `./bisg debug clean-cache`.

**Workstation B — `ict-em018kc6`, user `akashshingha`, 2x RTX 6000 Ada, shared**
- Ubuntu 24.04.3 LTS, no host ROS, 2x RTX 6000 Ada 48 GB, driver **580.105.08**, Docker 29.1.3 (data-root `/var/lib/docker`, `/` is 3.7 TB), 188 GB RAM, Threadripper PRO 7975WX. Multi-user: do not touch other users' processes.
- **GPU contention:** the user's vLLM server (`systemctl --user` unit `lc-chat.service`, ~46 GB per GPU) starves Isaac (PhysX "fail to launch kernel", crash ~45 s into boot). Disabled since 2026-10-06; stop it again before a sim run if it is back. Check `nvidia-smi` first when the sim crashes on boot here.
- Isaac Sim 6.0 + `./bisg smoke` + MAVROS verified 2026-10-06: ~55 s to `sim ready` + PX4 ready (headless).

**Both**
- Driver stays on the 580 branch (595.x/R590 segfaulted Isaac 5.1's renderer, `docs/plan.md` §12); `scripts/check_env.sh` hard-fails on any 59x driver. Keep that guard.
- GPU in containers needs the user in the `docker` group + NVIDIA Container Toolkit (`./bisg check`); after adding a user to the group, log in again (or `newgrp docker`).
