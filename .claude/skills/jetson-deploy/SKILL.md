---
name: jetson-deploy
description: "The real drone: deploy the containers to the Jetson Orin NX (`./bisg drone up`, `docker/zed/build.sh jetson`), flash and parameterise the Pixracer, bench and preflight checklists, pull flight logs. Use for anything that touches real hardware."
---

# jetson-deploy

Safety first: any step with props ON requires the RC kill switch verified that day and a second person.

## Images
- Preferred: build **natively on the Jetson**: `./bisg drone build` (bisg/ros:jazzy + bisg/zed:jetson; the arch picks the ZED tag, `ZED_VARIANT`). Cross-build from the workstation (qemu): `./bisg setup --arm64`.
- Target: Jetson Orin NX, JetPack 7.x: L4T **R39.2.1** on our board (`/etc/nv_tegra_release`, 2026-10-20), Ubuntu 24.04, CUDA 13. ZED image: base `stereolabs/zed:<sdk>-devel-l4t-<board L4T>`; `docker/zed/build.sh jetson` reads it from `/etc/nv_tegra_release` (our Orin NX: R39.2.1 -> `l4t-r39.2`; `ZED_L4T=r39.2` overrides). Mismatch = SDK refuses to start.
- On the Jetson: `./bisg drone up` / `down` / `status` / `logs [mavros|zed|bridge|video]` (compose profile `drone` of `docker/compose.yaml`, the same file as the sim).

## Pixracer
1. Build/flash `px4_fmu-v4_default` at the pinned tag (ADR-003) via QGC custom firmware or `make px4_fmu-v4_default upload`.
2. Load the same files the sim flies, in order: `docker/sim/px4/raptor.params`, then `ekf2_vio_flow_range.params` (QGC → Parameters → Tools → Load). Per-drone files do not exist yet. Set `MAV_SYS_ID` = n, reboot, confirm. Hardware-only values (`EKF2_BARO_NOISE`, real ZED `K`) are open todos.
3. Serial: TELEM2 ↔ Jetson UART, 921600; udev rule → `/dev/px4`.

## Bench checklist
Follow `docs/hardware.md` → "Bench checklist" in order; do not skip step 7 (failsafes).

## ZED in the compose file
- `docker/compose.yaml` service `drone-zed` runs `docker/zed/zed_drone.launch.py` (the same file the sim uses) with `docker/zed/zed.yaml`: topics `/drone_<n>/zed/zed_node/*`.
- Image `bisg/zed:jetson` = Stereolabs' L4T image + `docker/zed/Dockerfile.overlay` (CycloneDDS; the upstream image is Fast DDS only and `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` aborts without it). Build on the Jetson: `docker/zed/build.sh jetson`.
- Parity check on the bench: `python3 tests/zed_sdk_check.py --drone 1 --no-gt`; the same script passes in the sim (`./bisg zed check`). Hardware-only to-dos: `imu_fusion: true`, record the unit's real `K` in `docs/hardware.md`, frame prefix (B16), clock (B17). See `docs/zed-sdk-sim.md`.

## ZED Mini specifics
- USB 3 only; use a short, good cable; `lsusb` shows `Stereolabs`. Wrapper config `zedm.yaml`; `camera_model: zedm`.
- Positional tracking needs texture: warehouse-like scenes are fine, blank walls are not.

## Preflight (props on)
- Battery, props, kill switch, geofence loaded, `./bisg drone check`, `./bisg zed status` (tracking OK), EKF2 local position valid (`ekf2 status`), GCS link. (`vehicle/state.vio_ok` is in the contract, but `bisg_vehicle/health` is not built yet.)
- PX4 arms in OFFBOARD even with the ZED down (todo: "Arming without VIO"): confirm VIO by hand before every arm.
- First flight of a new build: manual hover on RC before any OFFBOARD.

## After flight
- Pull `.ulg` from the Pixracer (QGC or MAVLink FTP) and the Jetson container logs into `logs/<date>_<drone>/` (git-ignored).
- Note EV delay / innovation observations in `docs/hardware.md` tuning notes.
