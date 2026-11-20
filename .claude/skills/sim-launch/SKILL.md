---
name: sim-launch
description: "Isaac Sim + Pegasus + PX4 stack: start/stop/restart (`./bisg up|all|down`, sim / sim-headless profiles), boot problems, black window, headless/web/webrtc view, logs, caches; sim speed (RTF, slow sim, performance, `./bisg debug perf`); which world/scenario runs (`docker/sim/sim.yaml`, `outdoor.yaml`, `configs/*.yaml`, Warehouse, Rivermark, spawn pose, lighting) and the launcher (`docker/sim/launcher/`). Use for any sim run, sim config or sim performance question."
---

# sim-launch

Real commands live in `docs/runbook-sim.md`; this is the checklist Claude follows.

## Procedure (prefer the CLI: `./bisg up|wait|status|logs|smoke|down`, `./bisg debug ...`)
1. Preflight: `./bisg check` (driver on the 580 branch; any 59x hard-fails, `nvidia` runtime in `docker info`, `xhost +local:` for GUI, ≥ 6 GB free VRAM, ≥ 50 GB disk).
2. Start:
   - Full stack (the usual case): `./bisg all headless` = sim + PX4 bridge (MAVROS) + ros. Default world is the Warehouse, GPS-denied (`docker/sim/sim.yaml`), so PX4 is only ready once ZED odometry reaches EKF2.
   - GUI: `./bisg up gui`   headless: `./bisg up headless`   (both wait for PX4 ready; `--no-wait` to skip)
   - no argument: view and scenario come from `config/bisg.conf` (`SIM_VIEW`, `SIM_SCENARIO`); `./bisg config` shows the resolved values (docs/configuration.md)
   - scenario override: `./bisg up headless -c headless_fast` (name in `docker/sim/configs/` or a path); full stack: `SIM_SCENARIO=<path> ./bisg all headless` (an exported `SIM_CONFIG` is ignored, todo.md)
   - outdoor photorealistic world: `SIM_SCENARIO=/workspace/docker/sim/outdoor.yaml` (Isaac's Rivermark, `world: assets://...`; first boot downloads ~0.9 GB, the first minutes run at RTF 0.03 while shaders compile so start the ZED by hand with `./bisg zed up`; steady RTF ~0.4 vs Warehouse ~0.6-0.7)
   - watch a headless run: `./bisg up web` (browser view on TCP `SIM_WEB_PORT`, survives a VS Code/SSH tunnel) or `./bisg up webrtc` (interactive WebRTC, needs UDP 47998 → LAN/Tailscale only); `gui+webrtc` gives you both halves, `./bisg view` prints the URLs. Never use a stream for a timing/regression run — both force rendering on. docs/remote-access.md.
   - shell: `./bisg shell` (running sim) / `./bisg shell ros`
   - real ZED SDK in the sim: `./bisg up headless`, then `./bisg zed up` / `./bisg zed check` (skill `zed-sdk`; needs `./bisg zed build` once). Restart the sim whenever the wrapper restarts.
3. Wait: Isaac Sim 6.0 boots in ~30 s warm and ~190 s when the shader cache is empty (first boot, or after `./bisg debug clean-cache`); the launcher prints `[launch] INFO boot +Ns: <phase>` lines so you can see where the time goes. "Ready" = launcher prints `[launch] sim ready` and PX4 prints `INFO  [commander] Ready for takeoff!`. Use `timeout 600` when scripting.
4. Stop: `./bisg down` (or `./bisg stop`; `./bisg restart` keeps Tailscale up, the other two disconnect it when `TAILSCALE_WITH_SIM=1`). Confirm no stray `px4` process: `pgrep -a px4`.
5. Logs: `./bisg logs -f`; Isaac kit log: `./bisg debug kitlog`; evidence bundle: `./bisg debug report`.

## Diagnosis checklist
- Window never appears → X11: `echo $DISPLAY`, `xhost`, `/tmp/.X11-unix` mounted.
- Boots then exits → kit log for `Failed to create any GPU devices` (driver/runtime) or EULA env vars missing.
- Boot always ~190 s → the 6.0 RTX shader cache is not persisted: `/isaac-sim/kit/cache` must be the named volume `isaac-cache-kit` (compose), otherwise every new container recompiles ~140 s of shaders (Kit log: `Waiting for compilation of ray tracing shaders`).
- Slow steady state (rtf ~0.5-0.6 with the ZED twin) → expected on 6.0: mostly the camera renders, with Pegasus's per-step Python second (`docs/performance.md`, `docs/migration-errors.md` M8). `app.profile_s: 45` in a scenario prints a cProfile of the loop; for Tracy / Kit-level profiling load skill `profile-isaac-sim` (written for Isaac 6.2: check its flags against 6.0).
- `omni.services.livestream.nvcf` not found → that is the 5.1 WebRTC extension; 6.0 uses `omni.kit.livestream.app` (already in the launcher). The 6.0 base image's HEALTHCHECK is disabled in compose (it greps a Kit log path our launcher never writes).
- Container is up but `[launch] sim ready` never comes → read `./bisg logs` for the first Python traceback; `OmniHub ... Hub failed to launch` warnings are noise. For real tuning use `./bisg debug perf` and `docs/performance.md` (NVIDIA Sim Performance Optimization Handbook; `perf:` knobs in the scenario YAML, and the `headless_fast` profile for tests).
- GPU container will not start at all with an NVML "Driver/library version mismatch" → the host driver was upgraded without a reboot; `./bisg check` reports it.
- PX4 not connecting → hand over to `px4-sitl` skill (port 4560+i, TCP connect order).
- Cache reset (last resort): `./bisg debug clean-cache` (removes `isaac-cache-main`, `-compute`, `-kit`); not the `data`/`pkg` volumes.

## Never
- Do not run Isaac Sim natively on the host as part of a workflow (ADR-002).
- Do not leave a GUI sim running while starting headless tests (VRAM).
