# TODO

Live list only: finished items move to `archive/docs/todo-history-2026-10.md`. Phases and exit tests: [roadmap.md](roadmap.md).
Defects with causes: [bugs.md](bugs.md).

**State (2026-10-19):** single-drone twin on Isaac Sim 6.0, raptor in the **Warehouse** (`docker/sim/sim.yaml`: lamps ×0.5 +
ambient 2), GPS-denied by default (ZED VIO + LW20 + PMW3901 + baro). `./bisg vio check` / `vio bench` PASS there
([vio-campaign.md](vio-campaign.md)); `restamp_latency_ms` 100 on Workstation A. Kinetix flies whole-room tours on it.

## Done 2026-12-03 — one test command, error scan
- [x] `./bisg test [host]` (`scripts/test.sh`) and `./bisg debug errors`; new tests for scenario files, PX4 param files, bag profiles
  ([debugging.md](debugging.md)). Not covered yet: config layering in `scripts/_common.sh`, the launcher beyond scenario loading.

## Open 2026-11-13 — raptor.usd fails `usdchecker`
- [ ] `rotor0..3` author `diagonalInertia` without `principalAxes` (`build_raptor.py`), and the CAD meshes' `materialBind` subsets
  are `unrestricted` (CAD converter). Isaac loads it anyway; fix the rotor one in `build_raptor.py`.

## Done 2026-11-12 — raptor CAD refreshed from Onshape
- [x] `cad/raptor.step` re-exported from the Onshape assembly "Setup" (new parts: `cam-left`, `cam-right`, `Mounting V3`, two
  components) via the Onshape MCP (`~/tools/onshape-mcp`, keys in its `.env`) + REST download; `raptor_visual.usd` rebuilt with
  `step_to_usd.py`. `build_raptor.py` output is unchanged (mass/CoM/mounts come from the placeholder `raptor.yaml`, not the CAD).
- [x] **`./bisg raptor sync`** (`docker/sim/assets/vehicles/raptor/sync_onshape.py`): Onshape assembly -> STEP -> USDs in one command,
  skips parts hidden in Onshape (`cad/onshape_hidden.json`, merged into `cad.exclude` by `build_raptor.py`) and does nothing when the
  Onshape microversion is the one already built (`--force`). Verified end to end 2026-11-12 (~6 min); keys in `docker/.env`.
- [x] **ZED twin mount re-measured from the new CAD (2026-11-13)**: the camera sits 7.6 cm lower, below the frame on Mounting V3
  (CAD z -0.0909, was -0.015). Mount `[0.1205, 0, 0.0397]` -> `[0.1232, 0, -0.0362]` in `raptor.yaml`, `raptor.params` (EV_POS, FRD),
  `zed.yaml` `initial_base_pose`, `tests/drift_flight.py`. Not flown: `./bisg smoke`, `vio_flight`, `zed check`, `vio check` to run;
  `test_vio_eval` archive replay (`1-baseline`) now misses by 0.023 because the archived flights used the old lever arm.
  Still stale in the CAD: LW20/PMW3901 (CAD fwd ~0.016, yaml 0.060), motors/Jetson unchecked; `mass_groups.zed_mini` centre (shifts the CoM).
- [ ] If the redesign moved the motors, LW20 or Jetson: re-measure them from the CAD and update `raptor.yaml`, then re-run
  `build_raptor.py` and copy `raptor.usd` + `raptor_summary.json`; then `./bisg smoke`. Not run after the refresh.

## Done 2026-10-31 — scenes from outside the repo (Kinetix Q3)
- [x] `SCENES_DIR` (config/bisg.conf sim block, default `~/kinetix-data/scenes`; workstation A `/opt/kinetix-data/scenes` in
  `docker/.env`) is mounted read-only at `/scenes` in the sim; `to_ws` maps host paths in it, so `-c` / `SIM_SCENARIO` take a
  scene's own locator (`scenario: /workspace/docker/sim/sim.yaml` + `world: scene.usd` + spawn/lighting). docs/configuration.md.
  First user: Kinetix `office_buddha` (Isaac Office lobby + a scanned statue): boot 41 s, drone rests on the Office floor
  (its own GroundPlane collider), ZED camera/depth (96 % valid)/odometry OK, a 13-view NBV flight landed. The Office's 119 lamps
  are authored invisible, so a scene brings its own lights. Not run: `smoke` / `vio check` in the Office (default world unchanged).
- [ ] **Second flight on one sim run: slow yaw oscillation.** Kinetix `office_buddha`, 2nd NBV flight after land + disarm on the
  same sim (`kinetix/data/261031-013603_*`): position held to 3 cm, yaw swung -31..-60 deg around a -45 setpoint (~12 s period)
  in EKF2 *and* truth for the whole flight; the 1st flight and the same flight on a restarted sim tracked yaw to 0.1 deg. The
  bridge's health flapped `DEGRADED (low_motion_sensors_reliability)` 77x in that run. Suspects: EKF2/EV yaw state after re-arm, the
  compass. Workaround: restart the sim per capture. Also seen once: the ZED wrapper's port-30000 flake after a quick down/up (B18).

## Now — Warehouse pillars kept, brackets removed (2026-10-30)
- [x] **Decision: pillars in, wall brackets out** (world Q; `sim.yaml` `keep_only` without `SM_Bracket*`, `drop` of the trusses as before).
  Analysis behind it: **Were the pillars needed for VIO? Short flights no, long
  room scans yes (A/B 2026-10-30, 720p, same sim image, one run each; worlds P = committed: pillars + brackets in, Q = pillars in /
  brackets out, N = both out).** Hover view at 4.1 m facing +x: ORB corners 1532 / 1050 / 501, textured 8 px blocks 31 / 32 / 25 %
  (pillars and brackets each carry about half of what P has over N). `vio_flight` hover 120 s at 4.1 m: drift 0.08 / 0.08 /
  0.07 m/min, 5 m square: max error 0.17 / 0.13 / 0.28 m, all PASS (N failed the same 5 m square an hour earlier with z 0.34: noise
  is as large as the difference). The MRGCS NBV scan (Kinetix `roi_coverage`, the real use): P 24 views / 10 min, EKF2-vs-truth
  drift worst 0.52 m, compass drift -1 deg; N 17 views, drift 0.2 -> 0.65 m over 7 min, then 1.51 m (watchdog abort), compass 5.7 deg
  off. Older flights, same direction: pillars in (`163032` tour, 3.8-5.2 m) 0.3 m/min hover, out (two NBV scans this morning) 1.1-2.6
  m/min, but those two stalled at their first view and did not repeat in the later N run. Open: Q in an NBV scan, a repeat of N, and
  whether it is the compass (Manhattan walls/columns) or the ZED tracking. Chosen: Q (keeps two thirds of P's texture
  with a cleaner room); not yet flown in an NBV scan.

## Done 2026-10-28
- [x] **Pegasus: upstream merged into the fork** (ADR-010 amendment): `local` = `08c9954` + upstream `main` `e13dc65` (= `dev_6.0.1`:
  `PegasusOptimized` drone asset + `BoxWithCylinders_optimized.usdc`; neither used here) as merge `e51b9a3`, clean, pushed; pin
  `PEGASUS_TAG=local-e51b9a3`, `bisg/sim:6.0.0` rebuilt (rollback `bisg/sim:6.0.0-pre-e51b9a3`). Gate on the new image: `smoke` PASS,
  `vio_flight` PASS (0.093 / 0.028 / 0.079 m, 810 samples), `zed_depth_box` PASS (−12.9 mm), `zed check` PASS. A first gate run
  failed vio_flight / depth_box because the script ran `./bisg zed up` after `ZED_AUTOSTART` had started the wrapper (B18: the
  second connect gets no frames); not the pin. The submodule had been left on `main` (`e13dc65`) — `local` is checked out again.
- [x] **MAVROS plugin groups**: `docker/ros/mavros_lean.yaml` -> `docker/ros/mavros_plugins.yaml`, one list per group (`lean` = the
  21 plugins as before, `debug` = vibration, altitude, vfr_hud, esc_status, log_transfer). `MAVROS_PLUGINS=lean+debug` loads both
  (`+` joins any groups, `full` = stock); `docker/px4-bridge/entrypoint.sh` writes the union as the allowlist, an unknown group
  stops the container with the known names. Sim: `MAVROS_PLUGINS=lean+debug ./bisg px4-bridge up` -> 26 plugins,
  `mavros/vibration/raw/vibration` live. A new group is a new list in that file.
- [x] **raptor.params from the Sensors tab** (sim truth, Warehouse): `EKF2_MAG_TYPE 1` (magnetic heading), `EKF2_EV_CTRL 4` (ZED
  velocity only), `EKF2_HGT_REF 2` (range; back to 0 the same day, item below). Not yet re-flown: next `./bisg restart`, then the Sensors tab's analyse flight and the
  migration gate (`vio_flight`, `./bisg vio check`). The sim magnetometer is ideal; `push_px4_params.py --file raptor` would put
  the same on the Pixracer: re-check there first.
- [x] **`EKF2_HGT_REF 2` takes a height bias on take-off** (2026-10-28, Kinetix flights, ulog + Pegasus truth): with range as the
  reference PX4 v1.17 zeros the terrain gain of range and flow fusion, so nothing observes terrain; at liftoff it is re-initialised
  with var `EKF2_MIN_RNG`^2 and soaks up the climb's EV-vz/baro push, then stays: EKF z read +0.12 / +0.28 m over truth for the
  whole flight (2nd and 3rd flight of one PX4 boot, the bias adding up across take-offs: 0.45 m on the ground after the 3rd),
  -0.006 on a fresh boot. The Kinetix/GCS error plots show it as the "initial spike" (0.1 m over 2 m flown = 5 %). Options:
  back to `EKF2_HGT_REF 0` (baro ref; range then estimates terrain; no such ramp in the 2026-10-27 flights) or restart PX4
  between flights. **Done: `EKF2_HGT_REF 0`** (raptor.params), two Kinetix explore flights on one boot (`20261028-104849`,
  `105507`): no take-off ramp (|z err| <= 0.02 m for the first 60 s), terrain estimated again (`rng_terrain` 1), the 2nd flight
  starts at the 1st's height (no carry-over). Cost: z wanders mid-flight, explore views z p90 0.15 / 0.11 m, max 0.23 (range ref,
  fresh boot: 0.03), as on the 2026-10-27 baro flights. Not re-run: the migration gate / `./bisg vio check`.

## Done 2026-10-22
- [x] **Empty Warehouse**: new locator key `keep_only` (fnmatch globs over the world asset's top-level prims; the rest is
  deactivated, `launch.py` `keep_only_world_prims`). `sim.yaml` keeps floor + painted stripes, walls (+ corners, pilasters),
  ceiling, roof beams/pillars/brackets and the 2 lights: 173 prims kept, 118 deactivated (racks, pallets, bins, signs, wires,
  ceiling lamps). Lighting re-probed in the empty room (72 views x 25 settings): x0.5 + ambient 2 stays (on the optimum
  ridge, worse-of bright/dark texture 39.9 % vs best 41.9 % which loses the ZED view's brick texture; numbers in `sim.yaml`).
  New key `drop` (path globs inside the kept assets, `drop_world_prims`) removes the lattice trusses + knee braces hanging
  under the roof (`SM_PillarPartA_*/SM_PillarPartA_9M/Section1`, 10 meshes; the wall columns are Section0 and stay).
  `vio_flight --alt 1.2 --side -1.0` PASS: 6.5 / 2.2 / 9.7 cm before the truss drop, 10.2 / 6.4 / 9.3 cm after (one run
  each, the first empty-room run was 1.4 / 2.4 / 2.3). `./bisg vio check` in the final room **PASS**
  (`$ARCHIVE_DIR/vio_bench/20261022-113944-stallman2`): EV latency +0 ms, velocity scale 0.993 / 1.005, lever arm 1.8 cm,
  worst EKF2 horizontal 6.6 cm (full Warehouse: 7.3-9.1). The lighting probe ran with the trusses in place.

- [x] **Collision prevention off on the raptor** (`raptor.params` `CP_DIST -1`; PX4 reads −1 at boot): room scans fly close to
  the walls. PX4 v1.17 applies it only in Position mode and to stick nudges in Auto modes, not to Kinetix's OFFBOARD setpoints,
  so if a scan still stops short the cause is elsewhere. `iris.params` keeps 1.5 for `tests/collision_prevention.py`; the
  bridge's `obstacle_distance` stays on (QGC radar). Also applies to the Pixracer at its next `push_px4_params.py --file raptor`.

- [x] **Sim ZED fuses a high-rate IMU (2026-10-23): same tracking as the real camera** (AUTO = GEN_3 + `imu_fusion`; the
  zed.yaml `sim:` tracking deltas are gone). The extension's streamer library exports `ingest_imu` (timestamp + gyro + accel)
  but the extension never called it and streamed one orientation+accel sample per frame. `docker/zed/patches-isaac-ext/0001`
  (applied by `build_isaac_ext.sh`) adds a node input `imuSamples`, ingests each new sample before the next frame and switches to
  gen-2 streaming (`mode = 2`; mode 1 rejects ingested IMU); `zed_sdk_rig.py StreamImuFeeder` writes the physics IMU (every
  physics step, 120 Hz) into it. The SDK's gyro unit is deg/s: sent as rad/s the ZED frame tilted 12.9 deg in a `vio check`
  (0.13 deg after). `restamp_latency_ms` 165 -> 95. Route A/B (4.3 m, ~75 m, trusses removed), est-vs-GT median / max: GEN_3 +
  IMU 0.28-0.45 / 0.40-0.65 m over 4 runs, GEN_1 vision 0.24-0.29 / 0.68-0.71 (2), GEN_3 vision 0.72 / 1.01 (1). Gates: `vio check`
  PASS (`$ARCHIVE_DIR/vio_bench/20261023-034123-stallman2`: +0 ms, scale 1.003 / 1.005, EKF2 h max 7.8 cm), `smoke` PASS,
  `vio_flight` PASS (7.9 / 3.7 / 10.3 cm), `zed_depth_box` PASS (−25.5 mm), `zed test` OK. Open: the physics IMU is noiseless and
  bias-free at 120 Hz (the real ZED Mini: 800 Hz with noise) — add an IMU noise model and/or a faster physics rate before trusting
  sim-vs-real drift comparisons; `set_gravity_as_origin: true` in sim (now possible, not re-tested); report `ingest_imu` + mode 2
  to Stereolabs (zed-isaac-sim) so the patch can go
- [x] ~~superseded 2026-10-23 by the IMU feed above~~ **Sim ZED tracking GEN_1** (zed.yaml `sim:`; real camera unchanged: AUTO = GEN_3 + IMU). A Kinetix `roi_coverage` scan
  in the emptied Warehouse (roof trusses dropped) crashed into the south wall: GEN_3 visual-only drifted 2-4 m at 4.4 m height
  (frames' est vs GT), plus ~10 deg yaw jitter while hovering at plain walls. A/B on one route (scratch `high_route.py`: 4.3 m,
  1 m/s carrot, ~75 m, 30 s hover at the jitter spot), est-vs-GT horizontal median / p95 / max: GEN_3 + trusses 0.34 / 0.77 / 0.86,
  GEN_3 no trusses 0.72 / 0.83 / 1.01, GEN_1 + trusses 0.24 / 0.59 / 0.67, GEN_1 no trusses 0.29 / 0.64 / 0.71 m; GEN_1 + IMU
  fusion (Stereolabs' Isaac answer) 1.4 m off after 5 m, aborted at 3 m: the 90 deg rolled stream (below) blocks fusion. So
  trusses dropped again, GEN_1 in sim, `restamp_latency_ms` 100 -> 165 (GEN_1 is +65 ms); `./bisg vio check` PASS
  (`$ARCHIVE_DIR/vio_bench/20261022-153200-stallman2`: +0 ms, scale 0.992 / 0.983, lever 1.4 cm, worst EKF2 10.5 cm).
  One run per config: confirm with `./bisg vio bench` / a high profile before trusting the figures.

## Now — ZED VIO / localization ([vio.md](vio.md), [vio-campaign.md](vio-campaign.md))
- [ ] **EKF2 sources on the real drone** ([vio-drift.md](vio-drift.md) "Magnetometer vs ZED heading"): MRGCS **Sensors** tab
  (`sensor_check.py` + `sensor_analysis.py`, rewritten 2026-10-28; calibrations stay in QGC). *Analyse flight* (OFFBOARD 1.5 m:
  hover, 16 yaw steps of 45 deg, +-0.6 m height step, 1 m square, lands on the start point) compares magnetometer vs ZED heading
  (error per yaw step against the integrated FCU gyro: no truth needed), baro vs LW20 vs ZED height and flow vs ZED velocity,
  plus IMU noise / vibration / clipping, ZED stamp latency, Kinetix settle time / blur, and prints the `EKF2_*` params to set.
  Run it on the Pixracer after the QGC calibrations, with `MAVROS_PLUGINS=lean+debug` (vibration); a magnetometer verdict only
  means something there (the sim's is ideal). EKF2 can't take magnetometer + EV yaw together (v1.17 `mag_control.cpp`).
  `tests/compass_compare.py` = the passive recorder with ground truth (sim). Sim run 2026-10-28 (Warehouse, fresh sim, 184 s):
  vision heading 2.1 deg p90 vs truth (step error 0.7 / 2.0 deg), ideal magnetometer 0.7; range 0.003 m p90, ZED 0.022, baro
  0.042; flow 0.058 m/s vs ZED 0.046; EV lever arm fit 0.132 m (config 0.1205); EKF2 pose at capture 5.1 cm / 2.3 deg p90. Leads
  to check: vision stamps -30 ms vs the FCU gyro (`vio check` says +0 ms), flow scale 0.83 against truth.
- [x] **R9 wrapper crash** `can't compare times with different time sources` — **fixed 2026-10-21** (ADR-011). Throw site
  (`terminate_bt`, 2026-10-20, 2 s after spatial mapping started): `handleVideoDepthPublishing()` default-constructs
  `rclcpp::Time pub_ts` (RCL_SYSTEM_TIME), `publishVideoDepth()` leaves it unset on a repeated grab and, with
  `sensors_image_sync` on (sim), `pub_ts != TIMEZERO_ROS` throws. A wrapper bug, fixed upstream in PR #460 (`cd8bf73`), in no
  release yet: the wrapper is pinned to master `b19902d` (`ZED_WRAPPER_REF`), SDK stays 5.4.1. Gate on it: `./bisg smoke` PASS,
  `vio_flight --alt 1.2 --side -1.0` PASS (1.9 / 3.5 / 2.2 cm), `zed_depth_box` PASS (−22.9 mm, was −26), `./bisg zed test` OK.
- [x] Back to a wrapper **tag**: `v5.6.0` (2026-12-02, ADR-011 update; gates on Workstation A there)
- [ ] Rebuild the Jetson image from `v5.6.0` (`docker/zed/build.sh jetson`) before the next hardware run
- [ ] `zed_depth_box` front-face offset moves between sim boots (-17 to -38 mm, tol 30): find why (render, depth model warm-up) or
  widen the gate with a note
- [x] **Streamed ZED Mini IMU 90 deg rolled — fixed 2026-10-22.** Cause: the ZED_M asset (extension v5.2.1, same in v5.3.0;
  ZED_2i too) authors `Imu_Sensor` at orient (w, x, y, z) = (0.5, 0.5, −0.5, −0.5), while the stream conversion expects it aligned
  with the camera body. `zed_sdk_rig.py` sets it body-aligned (`STREAM_IMU_RPY`, per-vehicle override `sensors.zed.stream_imu_rpy`):
  the wrapper's `imu/data` at rest reads accel (0, 0, +9.81), rpy (0, 0, 0), and in flight matches the physics IMU (median 0.00,
  p95 0.04 deg). (Fusion solved 2026-10-23 by the high-rate IMU feed, entry above; as of 10-22:) Sim IMU fusion was not usable (no high-rate IMU in the stream): GEN_1 + fusion diverges on the first
  acceleration; GEN_3 + fusion (SDK 5.4.1: orientation as rotation prior, returns the WARNING code SENSORS_DATA_REQUIRED that the
  wrapper treated as failure -> fixed by `60f78bd` on our wrapper fork's `local`, ADR-011 amendment 2026-10-23)
  keeps translation at 0, the open Stereolabs GEN_3 + IMU bug (forum thread 11361). Sim stays GEN_1 vision-only (route A/B after
  the fix 0.24 / 0.65 / 0.68 m). Still open: `set_gravity_as_origin: true` in sim (now possible, not re-tested); asset IMU orientation +
  fusion results reported upstream: stereolabs/zed-isaac-sim#62 (2026-10-23); a high-rate IMU in the extension is the only route to sim fusion
- [x] **Wrapper fix upstream: stereolabs/zed-ros2-wrapper#463** merged, in release `v5.6.0`: the submodule is upstream again,
  the fork only carries PRs (ADR-011 update 2026-12-02)
- [ ] Fused cloud vs TF clocks: `fused_cloud` is stamped wall-clock now, the wrapper's TF with the streamed frame time (falls behind
  at ~rtf: −20 s, growing ~0.5 s per s, measured ~20 s after the wrapper started). Harmless for the map frame in Foxglove; matters for anything that looks TF up at the cloud's stamp (B17)
- [x] **VIO drift on long flights — cause found, heading fixed, sim default changed 2026-10-26** ([vio-drift.md](vio-drift.md),
  papers in [research/](research/reports/)). Long profile `tests/drift_flight.py` (5 laps, 359 m): the sim ZED loses its heading in
  in-place turns away from take-off (2-40 deg a slip, 115-209 deg over 320-360 m) and jumps its position with it; EKF2 followed (abort at
  3 m inside 26-36 m). Fix: zed-bridge Manhattan compass (`odometry.heading: manhattan`, heading from the room's walls in the ZED
  depth, slewed into the odometry) + ZED velocity/yaw only (`raptor.params`, `EKF2_EV_CTRL 12`): the 359 m flight landed at
  1.76 m max / 0.93 m RMS, Kinetix explore EKF2 max 0.62-0.98 m vs 1.50-2.73 m before. Sim only; real drone unchanged
- [ ] **Compass on the real camera** before `heading: manhattan` + `EKF2_EV_CTRL 12` go on the drone (vio-drift.md "What ships")
- [ ] **Position from the walls** (vio-drift.md "Open" 1): after the sim ZED depth's ~10 % short reading at 8-15 m is understood
- [ ] **Why the sim ZED slips** in the south-west of the Warehouse (GEN_3 + streamed IMU; clean at take-off: tests/yaw_wrap_test.py) —
  report to Stereolabs with an SVO of a slipping turn
- [ ] VIO loop closure: ZED GEN_3 `area_memory` (zed.yaml `pos_tracking`, off) bounds drift on revisits. The bridge side is built
  (`odometry.pose_source: map`: the map-frame pose through a slewed correction, since MAVROS cannot send a `reset_counter`), not
  flown; needs the wrapper's `reset_odom_with_loop_closure: false` (default true: `odom` jumps to the origin at a loop closure) and
  is exclusive with the compass today (vio-drift.md "Open" 2)
- [ ] EKF2 map origin vs spawn differs between boots: z −0.14 / +0.12 m (baro height origin), x −0.12 m (ZED odom origin ahead of the
  body). Kinetix measures it at start; anything else that assumes map = world − spawn should too
- [ ] **Yaw oscillation with `EKF2_EVA_NOISE 0.1`** (vio-campaign.md §4.5): 2 of 18 flights at 0.1, 0 of 36 at 0.01; mechanism not
  verified. `vio_eval.py` has a detector since 2026-10-26 (`yaw_oscillation`, gated: true yaw rate swinging both ways past 30 deg/s for >= 8 s;
  finds exactly `px4_defaults-r1` 20261017 and `no_eva_fix-r3` 20261018 of 70 campaign flights). Open: the same limit cycle at 0.01 / EV_CTRL 12 in a
  3.7 h-old sim (drift flight 2026-10-26, 2.5 Hz, 9 -> 200 deg/s, EKF2 yaw within 1.5 deg of truth; fresh sim hovers clean): cause not found
- [ ] **Arming without VIO** (safety, [vio.md](vio.md#arming-without-vio-safety-open)): PX4 arms in OFFBOARD with the ZED down (EKF2's
  at-rest fake position); seen live, 1.5 m off at liftoff. Gate takeoff on the zed-bridge `odometry ok` in
  `bisg_vehicle` `offboard_controller.wait_ready` and the tests
- [ ] ZED pose jump without a frame gap (0.42 m in one sample): EKF2 resets to it; consider `EKF2_EV_CTRL 12` on the drone if the
  (2026-10-24: a jump gate was built and tested, `docs/vio.md#jump-gate`: quiet on clean logs and fixes real events offline, but harms flights in the sim
  because EKF2's yaw follows the vision yaw. Open: an independent gyro-integrated rotation witness.)
  real ZED shows jumps
- [ ] ZED odometry gaps > 150 ms (4 in ~400 s, Simple Room; none in the Warehouse campaigns): find the source (render, grab, DDS);
  a real-rate IMU from the Isaac extension would let the sim SDK fuse it
- [ ] Run `./bisg vio bench` on Workstation B (its RTF sets its own `restamp_latency_ms`)
- [ ] `single_iris_vio` (Iris, vision height, no ToF/flow) still fails `vio_flight` on z (B17); the default raptor scenario passes.
  Fix or retire the scenario
- [ ] Switch `GEN_3` IMU-fused tracking on for the hardware bench (`positional_tracking.imu_fusion` is already true outside `sim:`)

## Now — ZED stack ([zed-stack.md](zed-stack.md), ADR-008)
- [x] QGC grid and Foxglove Camera tab are the same 2x2, left | chase / depth | confidence (2026-10-21). The PMW3901 flow drawing
  (`mosaic.FlowView`, `/drone_N/optical_flow/image`, its RViz display) is removed: plot `mavros/px4flow/raw/optical_flow_rad` (Foxglove Sensors tab).
  The map is skewed (median 0.6, p95 32 in the Warehouse), so on the 0-100 scale most of the tile is turbo's darkest blue
- [ ] **Apply `bisg/ros` rebuild** (GStreamer removed from its Dockerfile): `docker compose -f docker/compose.yaml build ros`
- [ ] Bridge CPU: `health` and `obstacle_distance` each deserialise every 720p depth frame in Python (0.31 cores); share one
  depth subscription / decimate before the Orin NX bench
- [ ] Repeat `./bisg zed bench` on the Orin NX: RAM is the constraint (mapping +4 GB, detection +4 GB, body tracking +7 GB)
- [ ] Obstacle avoidance closed loop: `tests/collision_prevention.py` fails while QGC's virtual joystick holds PX4's manual-control
  source; run it with the joystick off, then confirm the QGC proximity radar
- [ ] Area memory (`.area` of the lab) and `floor_alignment` for Kinetix T3 flights: decide at Phase 5 / Kinetix K6
- [ ] ROS graph findings ([ros-graph.md](ros-graph.md)): R1 two publishers on `zed/zed_node/imu/data` in the sim; R5/R6 RViz + QGC
  video carry most of the camera traffic (point cloud / right image off by default, video on demand); R8 per-drone MAVROS
  `uas_url` before Phase 6; R10 `/clock` at ~26 Hz
- [ ] Bridge modules not built: M11 MAVLink camera component, M5/M6 `FOLLOW_TARGET`/`LANDING_TARGET`, M7 PX4 GPS → ZED GNSS
  (`archive/docs/zed-px4-bridge.md` §2); one module + one fake-topic test at a time
- [ ] QGC click-through of the video stream and the Jetson nvenc path: untested
- [ ] B16 contract TF frame prefix vs the wrapper's unprefixed frames: decide with the swarm phase
- [ ] B18 the SDK connects once per sim run (2-3 failed connects per 20 boots): retry on Isaac Sim 6.0.1
- [ ] Real drone: measure baro noise near the floor and size `EKF2_BARO_NOISE`; `MC_YAWRATE_MAX 60` also caps Position-mode stick yaw;
  the EVA quirk also applies to `ekf2_vision.params` (Iris, not changed); real PMW3901 mount + Pixracer driver params
  (`SENS_EN_PMW3901`, `SENS_FLOW_ROT`); measure the camera's forward/vertical offset (CAD + placeholder CoM today)
- [ ] MAVROS segfault ~3 s after connecting (once, 2026-10-15; the container now restarts): cause unknown

## Now — sim / host
- [x] Outdoor world (2026-11-20): `docker/sim/outdoor.yaml` = sim.yaml in Isaac's Rivermark (`world: assets://...`, new in
  launch.py; spawn (-2, 2, 5.86)). Opt-in: `SIM_SCENARIO=/workspace/docker/sim/outdoor.yaml ./bisg all headless`. vio_flight PASS
  (6.8 / 2.8 / 8.1 cm) and `./bisg vio check` PASS (EV latency residual -10 ms with the Warehouse's 100 ms, velocity scale
  1.001/1.005, EKF2 horiz max 0.055 m; /opt/docker-archive/vio_bench/20261120-211009-stallman2); RTF 0.38 with the ZED wrapper (Warehouse 0.68 same box). Its first minutes run at RTF 0.03
  (shader compile of the new materials), so the 90 s ZED-port wait gave up: `./bisg zed up` by hand once sim is ready
- [x] Raptor rotor geometry (2026-11-20): `build_raptor.py` rebuild is byte-identical to the committed USD/summary (CAD export
  2026-11-14 is newer than the last Onshape edit). PX4 still used the Iris' `CA_ROTOR*` (0.30 x 0.43-0.49 m, symmetric); `raptor.params`
  now sets the raptor's motors from `raptor_summary.json`. Warehouse: hover_stability PASS (att std < 0.1 deg), vio_flight PASS
  (1.6 / 3.4 / 1.9 cm), `./bisg vio check` PASS (residual -5 ms, scale 0.991/0.999, EKF2 horiz 0.078 m, rtf 0.57;
  /opt/docker-archive/vio_bench/20261120-231549-stallman2). ZED: 16 Hz wall = ~29 Hz sim, health clean, wrapper ~7 % GPU / 0.9 GB
- [x] Raptor = Onshape "RAPTOR Whoop" / Setup (2026-11-21, read through the Onshape API, visible parts only): ZED Mini under the
  front of the frame (was on top), LW20 4.4 cm further back, PMW3901 at its real spot (was the LW20's), four 14 cm legs (landing
  contact; build_raptor.py adds leg-foot collision + grey struts), gimbal camera hidden in Onshape = not fitted (dropped from the
  visual). Mounts propagated to raptor.yaml, zed.yaml `initial_base_pose`, raptor.params (EKF2_*_POS, CA_ROTOR*, EKF2_MIN_RNG 0.136),
  spawn z 0.14. Mass 0.843 kg (placeholders). Warehouse: vio check PASS (residual +0 ms, scale 0.989/1.009, EKF2 horiz 0.071 m;
  /opt/docker-archive/vio_bench/20261121-143528-stallman2), hover_stability 30 s PASS (att std < 0.1 deg), vio_flight PASS (2.9/2.2/1.9 cm)
- [ ] Re-export the raptor visual: `raptor_visual.usd` is still the 2026-11-14 STEP (old legs/brackets excluded, ZED twin mesh shows
  the new spot). Onshape → Setup → Export STEP → `cad/raptor.step`, then step_to_usd.py + build_raptor.py; drop the strut shortcut
- [ ] `SIM_CONFIG=... ./bisg up` is ignored (SIM_CONFIG is not a conf key, so `BISG_SRC[SIM_CONFIG]` is never `environment`
  and SIM_SCENARIO wins, launch.sh ~53); `SIM_SCENARIO=...` works
- [ ] Not yet run in Isaac: `SIM_SCENARIO=single_iris ./bisg up gui` (window floating, chase pane, RTF with the chase camera)
- [ ] Not yet run after the autostart fix: a plain `./bisg all headless` that starts the wrapper + RViz by itself
- [ ] ZED twin at 15 fps (RTF 0.66) needs a depth fix before it can be the default (depth −40 mm FAIL); `launch.sh` claims an exported
  `SIM_CONFIG` wins but only `-c` does
- [ ] Delete by hand (root-owned, outside git): `docker/ros/ros2_ws/src/bisg_perception/`, `bisg_vehicle/__pycache__/`,
  `docker/ros/ros2_ws/*.stale/`
- [ ] Foxglove `kinetix.json` layout (2026-10-20; `FOXGLOVE_LAYOUT=kinetix`, `docker/ros/foxglove/README.md`): the user scripts pass
  `tsc --strict` and a Node run on fake events; not yet looked at in the browser during a Kinetix tour (path line style keys,
  `camera_info` frustum, plots of `/studio_script/*`)
- [ ] Foxglove `raptor.json` reworked 2026-10-20 (Flight: 3D + altitude + x/y only; Sensors: six plots with top legends; Debug: /rosout + MAVLink
  log; Graph tab; no status strip) and `spatial_mapping.enabled: true` in zed.yaml, with `mapping/fused_cloud` in the Flight 3D panel:
  not yet looked at in the browser. The ZED wrapper already connected once in the current sim run (B18): `./bisg restart`, then `zed up`,
  to see the fused cloud; check it builds up the room, and the +4 GB RAM and sim speed with mapping on
- [ ] `TAILSCALE_WITH_SIM=1` (2026-10-20): down/up cycle verified on Workstation A (stallman2, host daemon, operator set);
  Workstation B still needs `sudo tailscale set --operator=$USER` if it uses a host daemon (container mode needs nothing)
- [ ] Foxglove over a VS Code tunnel through the single port (`ws://<host>:8080/ws`, 2026-10-20): checked in headless Chromium on the
  host, not yet from the remote VS Code client
- [ ] Remote access: verify the WebRTC client + browser view from an off-site machine over Tailscale
- [ ] **`net.core.rmem_max`** (needs sudo) on Workstation B: until set, HD720 images do not cross containers over CycloneDDS
  (`ZED_RMW=rmw_fastrtps_cpp` is the fallback)
- [ ] Remaining answers → `hardware.md`: Orin NX RAM variant, L4T/CUDA, frame/motor/battery, Pixracer firmware, site
- [ ] **Bench day (Orin NX + Pixracer + ZED Mini)**: `docker/zed/build.sh jetson`; `tests/zed_sdk_check.py --drone 1 --no-gt`; the unit's
  real `K` into `hardware.md`; trajectory vs tape measure; MAVROS lean idle CPU / command RTT with the wrapper running
- [ ] Offboard-loss / RC-loss failsafe for GPS-denied flight (Land/Hold are unusable there, `bugs.md` B1): pick and prove one in SITL
- [ ] Manual: real QGroundControl session, real WebRTC client, `vehicle reset`
- [ ] PX4 bridge: the serial (`--hw`) path on a real Pixracer, `bisg/px4-bridge` built on arm64, per-drone `PX4_BRIDGE_DRONE_N`,
  one MAVSDK gRPC port per host; port the ZED bridge's output if MAVSDK or xrce ever becomes the default

## Next — Isaac Sim 6.0 follow-ups ([migration-errors.md](migration-errors.md))
- [ ] Pegasus per-step cost (M8): batch force/torque + propeller visuals on the submodule `local` branch; gate with smoke +
  `vio_flight` + `zed_depth_box`. The camera renders cost more than Pegasus now ([performance.md](performance.md))
- [ ] Decide what `headless_fast` means now (M9)
- [ ] Push `isaac-5.1-baseline` and `migrate/isaac-6.0` (your call) and merge
- [ ] Port the sensors off deprecated APIs (`isaacsim.sensors.camera`, `isaacsim.core.utils`, ros2 bridge shim) before 6.1 (M12)
- [ ] Re-test whether the NVIDIA 59x driver crash exists on 6.0 (keep the `check_env.sh` guard until then)
- [ ] Isaac ROS 4.6: not in `plan.md`; needs its own plan first

## Later — phases ([roadmap.md](roadmap.md))
- Phase 2: `bisg_msgs` (VehicleState/VehicleCmd/Task; `check_contract.py` reports `vehicle/state` PENDING until then),
  `bisg_bringup` launch; rebuild `bisg/ros:arm64`
- Phase 4 assets: weigh the raptor (masses/CoM are placeholders), real thrust-plane height, Pegasus thrust curve + PX4 airframe/gains
  for a 0.8 kg 5" whoop (the sim-only rate block in `raptor.params` is interim), re-copy `CA_ROTOR*` after weighing (CoM moves), check the ZED mount against the
  camera image; site capture → `docker/sim/worlds/<site>`; scenario YAMLs `hover_check`, `square`, `survey_strip`, `inspect_structure`
- Phase 5 hardware: L4T/CUDA record, arm64 image pulls, udev `/dev/px4`, Pixracer flash + params, `real_drone.launch.py`, bench
  checklist → feed numbers back to the vehicle model. Our Orin NX is L4T **R39.2.1** (found by the 5.1-era Jetson commit 0f33b6f,
  merged into main 2026-10-21 with the 6.0 side kept): `docker/zed/build.sh jetson` now reads the L4T from the board and tags
  `bisg/zed:jetson` (untested on the Jetson). Not ported from 0f33b6f: FCU auto-detect (`/dev/px4` → USB PX4 → MAVLink UART,
  `scripts/fcu_probe.py`, `FCU_BAUD`) — the drone profile still needs `/dev/px4` or `DRONE_FCU_URL`
- Phase 6 swarm in sim: `vehicles:` list (2/4/8 work), `scripts/gen_compose.py`, `bisg_fleet`, VRAM budget (one sim per GPU, boots
  staggered). Phases 7-8: hardware swarm (zenoh/DDS plan, kill switch), scenario runner + CI

## Parked
ArduPilot backend · Isaac Lab / RL for swarm policies · per-drone lidar if one is ever mounted · ZED `Sim2Real` post-process
(`applyZedSim2Real`) to narrow the render-vs-camera gap
