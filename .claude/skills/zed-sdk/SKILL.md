---
name: zed-sdk
description: "Everything ZED: `docker/zed/zed.yaml` (the only ZED config: depth mode, resolution, tracking, mapping, AI modules), the real ZED SDK + zed_wrapper on the Isaac ZED Mini twin, the PX4 bridge (odometry restamp/latency, obstacle distance, health), QGC video, `./bisg zed plan|set|up|status|check|test`, ZED performance/optimisation, extension builds, sim-to-Jetson ZED parity. Use for any ZED question, setting or change."
---

# zed-sdk

Full docs: `docs/zed-stack.md` (**what the ZED does and how it is configured: `docker/zed/zed.yaml`, PX4 bridge, QGC video**) and `docs/zed-sdk-sim.md` (architecture, deviations from hardware, troubleshooting). This is the working checklist.

**Every ZED feature is switched in `docker/zed/zed.yaml`** — never edit wrapper params anywhere else. `./bisg zed plan` shows what is on and the topics; `./bisg zed set object_detection.enabled=true` edits one key (validated against the wrapper's own config); `./bisg zed up` starts the wrapper + the services the YAML enables (`services.px4_bridge`, `services.qgc_video`); `./bisg zed enable <module> on|off` toggles AI/mapping in the running wrapper.

## What it is
Stereolabs'
`zed-isaac-sim` extension (v5.2.x, **Isaac Sim 6.0 only**; the 5.1 line has ZED X only) streams a `ZED_M` twin into the unmodified
`zed_wrapper` (image `bisg/zed:desktop`, the Jetson's recipe), which publishes `/drone_<n>/zed/zed_node/*`.

## Run
1. Once: `scripts/fetch_sources.sh`, `./bisg zed build`, `./bisg zed image`. The sim image needs the extension's runtime libs (`docker/sim/Dockerfile`).
2. `./bisg up headless && ./bisg wait`
3. `./bisg zed up` (after the sim, never before; it waits for frames and retries a missed first connect once; then it starts the bridge/video services). The default scenario is GPS-denied with the bridge's odometry on, so PX4 is only ready once the SDK odometry reaches EKF2: when starting by hand, run it while `./bisg all` is still waiting for PX4. **Never `zed up` twice against one sim run** (B18).
4. `./bisg zed check` (`--seconds N`, flags in `tests/zed_sdk_check.py`). To check motion: fly `tests/vio_flight.py` in `bisg-ros` while it samples (`--seconds` longer than the flight).
5. Restart rule: the SDK connects once per sim run (B18). Restart the sim whenever the wrapper restarts.

## Rules that bit us (do not re-learn them)
- The ZED asset is a rigid body: attach it with a **FixedJoint** to the vehicle `body` (`zed_sdk_rig.py`). Nested reference = camera never moves = identical frames = `Duplicate frame detected` -> `CORRUPTED FRAME`, odom 0.000.
- Never place the camera inside a visible mesh (black frames). Mount `x >= 0.18` on the Iris.
- Stream carries a **frame-rate IMU** only: the `sim:` block of `docker/zed/zed.yaml` sets `imu_fusion: false` + `sensors_image_sync: true`; the sim publishes `imu/data` itself. GEN_3 with IMU fusion aborts (`HIGH FREQUENCY SENSORS DATA REQUIRED`).
- Wrapper `pos_tracking_mode` values: `AUTO | GEN_1 | GEN_3` (no GEN_2).
- Namespace: use `docker/zed/zed_drone.launch.py` (gives `/drone_<n>/zed/zed_node/...`); `zed_camera.launch.py namespace:=drone_1` drops `zed_node`.
- ZED image is Fast DDS only; `docker/zed/Dockerfile.overlay` adds Cyclone. Big topics need `net.core.rmem_max >= 10 MB` (`./bisg check` warns); no-sudo fallback `ZED_RMW=rmw_fastrtps_cpp`.
- Rates: judge in **sim time** (sim rtf ~0.5-0.6 on 6.0 with the twin); the check script divides by the `/clock` rtf.
- Wrapper is pinned to upstream master `b19902d` (`ZED_WRAPPER_REF`, ADR-011) for the R9 fix (`can't compare times with different time sources`); no release has it yet. The `zed` service preloads `docker/zed/debug/terminate_bt.cpp`: `docker logs bisg-zed-1 | grep terminate_bt` shows the throw site of any other uncaught exception. Never `git submodule update --remote` the wrapper.
- The SDK reads the streamed ZED Mini IMU rolled 90 deg: keep `set_gravity_as_origin: false` in the zed.yaml `sim:` block, or the spatial map comes out rolled.
- Intrinsics come from the extension's lens (HD720 `fx` 529.8), not the real unit: consumers read `camera_info`.
- One odometry source per run: the wrapper (`vio_mock` and `./bisg vehicle` were removed 2026-10-07). SDK odometry reaches PX4 through the bridge's `odometry` module (`restamp: true` in sim: PX4 runs on `/clock`, the wrapper on wall time — B17); on in the sim since 2026-10-15 (GPS-denied default). After any change to odometry/restamp: `./bisg zed test`, then `./bisg vio check`.
- Topic names are the SDK 5.4.1 ones (`left/color/rect/image`, not `image_rect_color`).
- A new bridge module (`zed_stack/bridge/`) needs a case in `tests/zed_bridge_fake.py`; run `./bisg zed test` (no sim).
- `services.px4_bridge.odometry.restamp_latency_ms` (sim) is wall-clock latency x RTF, calibrated at RTF ~0.6 (Warehouse; 100 ms). It does not scale linearly: Rivermark (`outdoor.yaml`, RTF 0.38) left only -10 ms residual with 100 (vio check PASS 2026-11-20), so one value serves both. Recheck with `./bisg vio check` when RTF moves a lot.
- Cost: the wrapper uses ~5 % of the GPU next to Isaac (2026-11-20, NEURAL_PLUS, RTX 4500); it is not what limits sim RTF.
- Disk: Docker's data-root is `/opt/docker-data` (1.3 TB free); packman needs ~12 GB (cache `~/.cache/packman` on `/`, override with `PACKMAN_CACHE`).

## Diagnose
`./bisg zed status` (rates + health), `./bisg zed logs`, `ls /dev/shm/sl_local_*` (stream exists only while the timeline plays), `./bisg logs | grep "zed sdk rig"`. Table in `docs/zed-sdk-sim.md#troubleshooting`.

## Port to the Jetson
Same launch file + `docker/zed/zed.yaml` (`ZED_STACK_SIM=0`: no `sim:` deltas), no `sim_mode`; `./bisg drone up`; `docker/zed/build.sh jetson`; `python3 tests/zed_sdk_check.py --drone 1 --no-gt`. Re-check the hardware to-dos (IMU fusion on, real `K`, frame prefix B16, clock B17).
