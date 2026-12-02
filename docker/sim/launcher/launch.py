#!/usr/bin/env python3
"""
bisg_isaac Pegasus launcher — YAML-driven Isaac Sim standalone app.

    /isaac-sim/python.sh docker/sim/launcher/launch.py --config docker/sim/configs/single_iris.yaml

Reads the scenario file, creates the SimulationApp (headless or not), loads the
world, spawns each vehicle with a PX4 MAVLink backend (PX4 SITL autolaunched by
Pegasus, instance = vehicle id), then steps the world until the app closes,
SIGTERM arrives, or app.exit_after_s elapses. Prints "[launch] sim ready" once
the first physics step has run so tests know when to start talking MAVLink.

Only stdlib + yaml is imported before SimulationApp is created (Isaac crashes if
any omni/isaacsim module is imported earlier).
"""
import argparse
import logging
import os
import signal
import sys
import time

import yaml


def parse_args():
    p = argparse.ArgumentParser(description="bisg_isaac Pegasus launcher")
    p.add_argument("--config", default=os.environ.get("SIM_CONFIG", "/workspace/docker/sim/configs/single_iris.yaml"))
    p.add_argument("--headless", action="store_true", help="force headless (also SIM_HEADLESS=1)")
    args, _ = p.parse_known_args()  # kit appends its own args
    return args


def expand_locator(cfg, path):
    """The locator keys of docker/sim/sim.yaml (what the sim runs) -> the plain scenario keys. `scenario` and `vehicle` are
    files loaded first (like `extends`), `model` is paths.drone, `world` a Pegasus preset name or a .usd path, `px4_params`
    is px4.params, `objects` / `light_scale` / `ambient_light` / `keep_only` / `drop` are world.<same key>. Relative paths are relative to the
    locator file."""
    here = os.path.dirname(path)

    def where(p):
        return p if os.path.isabs(p) or "://" in p else os.path.normpath(os.path.join(here, p))   # URLs as given
    bases = [cfg.pop(k) for k in ("scenario", "vehicle") if cfg.get(k)]
    for k in ("scenario", "vehicle"):
        cfg.pop(k, None)
    extra = cfg.get("extends") or []
    if bases:
        cfg["extends"] = bases + ([extra] if isinstance(extra, str) else list(extra))
    if cfg.get("model"):
        cfg.setdefault("paths", {})["drone"] = where(cfg["model"])
    cfg.pop("model", None)
    world = cfg.pop("world", None)
    if isinstance(world, str):
        is_usd = world.endswith((".usd", ".usda", ".usdc", ".usdz"))
        cfg["world"] = {"usd_path": where(world), "preset": None} if is_usd else {"preset": world, "usd_path": None}
    elif world is not None:
        cfg["world"] = world
    if "px4_params" in cfg:
        cfg.setdefault("px4", {})["params"] = cfg.pop("px4_params")
    for key in ("objects", "light_scale", "ambient_light", "keep_only", "drop"):
        if key in cfg:
            cfg.setdefault("world", {})[key] = cfg.pop(key)
    if cfg.get("spawn"):
        cfg.setdefault("paths", {})["spawn"] = cfg["spawn"]
    cfg.pop("spawn", None)
    return cfg


def load_scenario(path):
    """Read a scenario YAML. `extends: <file>` or a list of files (relative to this file) loads those scenarios first, in
    order, and deep-merges this one over them (later wins; lists are replaced, not added), so a variant only lists what
    it changes. A locator file (docker/sim/sim.yaml) is expanded first (expand_locator)."""
    with open(path, "r") as f:
        cfg = expand_locator(yaml.safe_load(f) or {}, path)
    bases = cfg.pop("extends", None)
    if not bases:
        return cfg

    def merge(a, b):
        out = dict(a)
        for k, v in b.items():
            out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
        return out
    merged = {}
    for base in [bases] if isinstance(bases, str) else bases:
        merged = merge(merged, load_scenario(os.path.join(os.path.dirname(path), base)))
    return merge(merged, cfg)


def apply_paths(cfg):
    """Top-level `paths:` (filled by expand_locator from docker/sim/sim.yaml): `drone` is the vehicle USD for every vehicle that
    has no usd_path of its own, `environment` is world.usd_path (null = keep world.preset), `spawn` the first vehicle's pose."""
    paths = cfg.pop("paths", None) or {}
    if paths.get("environment"):
        cfg.setdefault("world", {})["usd_path"] = paths["environment"]
    if paths.get("drone"):
        for v in cfg.get("vehicles", []):
            v.setdefault("usd_path", None)
            v["usd_path"] = v["usd_path"] or paths["drone"]
    if paths.get("spawn") and cfg.get("vehicles"):  # sim.yaml `spawn:` = the first vehicle's start pose
        cfg["vehicles"][0].update({k: paths["spawn"][k] for k in ("position", "yaw_deg") if k in paths["spawn"]})
    return cfg


ARGS = parse_args()
CFG = apply_paths(load_scenario(ARGS.config))

APP_CFG = CFG.get("app", {})
HEADLESS = bool(APP_CFG.get("headless", False)) or ARGS.headless or os.environ.get("SIM_HEADLESS", "0") == "1"
RENDER = bool(APP_CFG.get("render", True))
# Seeing a headless run (docs/remote-access.md). SIM_STREAM is what ./bisg derives from
# SIM_VIEW (config/bisg.conf or `./bisg up web|webrtc`); it wins over `app.stream:` here.
#   webrtc  interactive, Isaac Sim WebRTC Streaming Client, TCP 49100 + UDP 47998 (needs UDP: LAN/Tailscale)
#   web     still frames over one TCP port, so it survives a VS Code / SSH tunnel
#   both    run the two together
STREAM = str(os.environ.get("SIM_STREAM") or APP_CFG.get("stream") or "off").strip().lower()
STREAMING = STREAM in ("webrtc", "on", "true", "1", "yes", "both")
WEB_VIEW = STREAM in ("web", "browser", "both")
VIEW = STREAMING or WEB_VIEW
STREAM_ADDR = (os.environ.get("SIM_STREAM_ADDR") or APP_CFG.get("stream_addr") or "").strip()
WEB_PORT = int(os.environ.get("SIM_WEB_PORT") or APP_CFG.get("web_port") or 8899)
WEB_INTERVAL = float(os.environ.get("SIM_WEB_INTERVAL") or APP_CFG.get("web_interval") or 1.0)

# Configure only our named logger: touching the root logger would relabel Isaac's own
# DEBUG output (omni.*, pxr) with the [launch] prefix.
LOG = logging.getLogger("launch")
LOG.setLevel(getattr(logging, str(APP_CFG.get("log_level", "INFO")).upper(), logging.INFO))
_h = logging.StreamHandler(sys.stdout)
_h.setFormatter(logging.Formatter("[launch] %(levelname)s %(message)s"))
LOG.addHandler(_h)
LOG.propagate = False
LOG.info("config=%s headless=%s render=%s view=%s", ARGS.config, HEADLESS, RENDER, STREAM if VIEW else "off")
_T0 = time.time()


def phase(what):
    """Boot-phase timing: `[launch] INFO boot +NNs: <what>` (where the cold/warm boot time goes)."""
    LOG.info("boot +%.0fs: %s", time.time() - _T0, what)

# ---------------------------------------------------------------------------
# Isaac Sim must be created before any other omni / isaacsim / pegasus import.
# ---------------------------------------------------------------------------
from isaacsim import SimulationApp  # noqa: E402

# Performance knobs (docs/performance.md; NVIDIA "Sim Performance Optimization Handbook").
# Every key below is a real SimulationApp launcher option in Isaac 5.1/6.0; `extra_args` are
# passed straight to Kit as command-line settings.
PERF = CFG.get("perf", {}) or {}
_app_cfg = {"headless": HEADLESS}
if (CFG.get("app") or {}).get("viewport_hud", True):
    # Kit's own viewport HUD (the "Display > Heads Up Display" menu), on at start instead of by hand.
    # displayOptions bitmask: SimulationApp's default 3094 + FPS (1<<0), Device (1<<13), Host (1<<14) memory.
    _app_cfg["display_options"] = 3094 | (1 << 0) | (1 << 13) | (1 << 14)
for _k in ("disable_viewport_updates", "limit_cpu_threads", "sync_loads", "renderer",
           "active_gpu", "physics_gpu", "multi_gpu", "max_gpu_count", "width", "height",
           "anti_aliasing", "denoiser", "fast_shutdown"):
    if PERF.get(_k) is not None:
        _app_cfg[_k] = PERF[_k]
# Headless runs never need viewport updates; opt out explicitly unless the config says otherwise.
if HEADLESS and "disable_viewport_updates" not in _app_cfg:
    _app_cfg["disable_viewport_updates"] = True

if VIEW:
    # Both view modes send a rendered viewport over the network: the headless/perf shortcuts that
    # skip rendering would hand the client a frozen black image, so undo them here.
    if not RENDER:
        LOG.warning("view on: forcing render=true (app.render was false; nothing to show otherwise)")
        RENDER = True
    if _app_cfg.get("disable_viewport_updates"):
        LOG.warning("view on: re-enabling viewport updates (a viewed viewport must keep drawing)")
    _app_cfg["disable_viewport_updates"] = False
    _app_cfg.setdefault("hide_ui", False)                 # the client shows the normal Isaac UI
    _app_cfg.setdefault("renderer", "RaytracedLighting")
    _app_cfg.setdefault("width", 1280)                    # view resolution (VRAM: risk R1)
    _app_cfg.setdefault("height", 720)
    _app_cfg.setdefault("window_width", 1920)
    _app_cfg.setdefault("window_height", 1080)

_extra = list(PERF.get("extra_args") or [])
if PERF.get("skip_material_loading"):          # big load-time win, but untextured: physics-only tests
    _extra.append("--/app/renderer/skipMaterialLoading=true")
if PERF.get("min_frame_rate") is not None:     # PhysX catch-up clamp: higher = favour FPS over sim-time
    _extra.append(f"--/persistent/simulation/minFrameRate={int(PERF['min_frame_rate'])}")
if PERF.get("physx_threads") is not None:
    _extra.append(f"--/persistent/physics/numThreads={int(PERF['physx_threads'])}")
if STREAMING:
    # Isaac 6.0: omni.kit.livestream.app (the 5.1 omni.services.livestream.nvcf is gone). Its defaults live in
    # isaacsim.exp.full.streaming.kit, which the python kit we run does not load, so set them here.
    _extra += ["--/exts/omni.kit.livestream.app/primaryStream.signalPort=49100",
               "--/exts/omni.kit.livestream.app/primaryStream.streamPort=47998",
               "--/exts/omni.kit.livestream.app/primaryStream.streamType=webrtc"]
    if STREAM_ADDR:
        # Clients outside this machine need the address they should send media to (LAN/public IP).
        _extra.append(f"--/exts/omni.kit.livestream.app/primaryStream.publicIp={STREAM_ADDR}")
# ZED SDK mode (docs/zed-sdk-sim.md): the zed-isaac-sim extension must be on Kit's path before Kit starts.
from zed_sdk_cfg import EXT_ID as ZED_EXT_ID, ext_folder as zed_ext_folder  # noqa: E402 (stdlib only)
ZED_SDK_RIG = any(((v.get("sensors") or {}).get("zed") or {}).get("enabled", False) for v in CFG.get("vehicles", []))
if ZED_SDK_RIG:
    _extra += ["--ext-folder", zed_ext_folder(), "--enable", ZED_EXT_ID]
    LOG.info("ZED SDK mode: extension %s from %s", ZED_EXT_ID, zed_ext_folder())
if _extra:
    _app_cfg["extra_args"] = _extra
LOG.info("SimulationApp config: %s", _app_cfg)

simulation_app = SimulationApp(_app_cfg)
phase("SimulationApp up")

if STREAMING:
    # Same sequence as NVIDIA's own standalone example
    # (/isaac-sim/standalone_examples/api/isaacsim.simulation_app/livestream.py).
    from isaacsim.core.experimental.utils.app import enable_extension  # noqa: E402

    simulation_app.set_setting("/app/window/drawMouse", True)
    if not enable_extension("omni.kit.livestream.app"):
        raise SystemExit("[launch] could not enable omni.kit.livestream.app — WebRTC stream unavailable")
    _where = STREAM_ADDR or "127.0.0.1"
    print(f"[launch] livestream webrtc ready — connect the Isaac Sim WebRTC Streaming Client to {_where} "
          f"(TCP 49100 signalling, UDP 47998 media)", flush=True)

import omni.timeline  # noqa: E402
import omni.usd  # noqa: E402
# Isaac Sim 6.0 removed omni.isaac.core.World (archive/docs/migrate.md §14): physics/render settings, the physics
# clock and per-step callbacks now come from SimulationManager / RenderingManager.
from isaacsim.core.rendering_manager import RenderingManager  # noqa: E402
from isaacsim.core.simulation_manager import SimulationEvent, SimulationManager  # noqa: E402
from scipy.spatial.transform import Rotation  # noqa: E402

from pegasus.simulator.params import ROBOTS, SIMULATION_ENVIRONMENTS  # noqa: E402
from pegasus.simulator.logic.backends.px4_mavlink_backend import PX4MavlinkBackend, PX4MavlinkBackendConfig  # noqa: E402
from pegasus.simulator.logic.vehicles.multirotor import Multirotor, MultirotorConfig  # noqa: E402
if PERF.get("pegasus_fast", True):   # per-step speed-ups for Pegasus on 6.0 (docker/sim/launcher/pegasus_fast.py)
    import pegasus_fast  # noqa: E402
    pegasus_fast.apply()
from pegasus.simulator.logic.interface.pegasus_interface import PegasusInterface  # noqa: E402
phase("pegasus imported")


class WebView:
    """Serve the viewport as a still image over one TCP port.

    The WebRTC client needs UDP 47998, which a VS Code / SSH port forward cannot carry.
    This is the fallback that survives such a tunnel: forward SIM_WEB_PORT and open the page
    in a browser (docs/remote-access.md). Frames are captured from the main thread in the
    physics loop; the HTTP thread only hands out the last finished PNG.
    """

    def __init__(self, port, interval, directory="/tmp/bisg-view"):
        self.port = int(port)
        self.interval = max(float(interval), 0.1)
        self.dir = directory
        self.paths = [os.path.join(directory, "a.png"), os.path.join(directory, "b.png")]
        self.idx = 0
        self.ready = None        # last capture known to be complete
        self.pending = None      # capture in flight
        self.t_last = 0.0
        self.enabled = True
        os.makedirs(directory, exist_ok=True)

    def _page(self):
        return f"""<!doctype html><html><head><meta charset="utf-8">
<title>bisg sim view</title><style>
 body{{margin:0;background:#111;color:#ddd;font:14px system-ui,sans-serif;display:flex;
      flex-direction:column;height:100vh}}
 header{{padding:6px 10px;background:#1b1b1b;border-bottom:1px solid #333}}
 img{{flex:1;min-height:0;object-fit:contain;width:100%}}
 #msg{{padding:10px}} code{{color:#8ab4f8}}
</style></head><body>
<header>bisg sim — still view, refresh {self.interval:g}s.
 Interactive view: WebRTC client (see <code>./bisg stream</code>).</header>
<div id="msg">waiting for the first frame (the sim renders it once the world is loaded)…</div>
<img id="v" alt="" style="display:none">
<script>
 const img=document.getElementById('v'), msg=document.getElementById('msg');
 function tick(){{
   const n=new Image();
   n.onload=()=>{{img.src=n.src;img.style.display='';msg.style.display='none';}};
   n.src='/frame.png?t='+Date.now();
 }}
 tick(); setInterval(tick, {int(self.interval * 1000)});
</script></body></html>""".encode()

    def start(self):
        import http.server  # noqa: WPS433
        import socketserver  # noqa: WPS433
        import threading  # noqa: WPS433

        view = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _send(self, code, body, ctype):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):  # noqa: N802
                if self.path.startswith("/frame.png"):
                    try:
                        with open(view.ready, "rb") as fh:
                            self._send(200, fh.read(), "image/png")
                    except (TypeError, OSError):
                        self._send(503, b"no frame yet", "text/plain")
                elif self.path in ("/", "/index.html"):
                    self._send(200, view._page(), "text/html; charset=utf-8")
                else:
                    self._send(404, b"not found", "text/plain")

            def log_message(self, *_args):  # keep Kit's stdout readable
                pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True

        try:
            self.server = Server(("0.0.0.0", self.port), Handler)
        except OSError as exc:
            LOG.warning("web view disabled: cannot bind port %d (%s)", self.port, exc)
            self.enabled = False
            return
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        print(f"[launch] web view ready — http://{STREAM_ADDR or '127.0.0.1'}:{self.port}/ "
              f"(still frames every {self.interval:g}s; forward TCP {self.port} to reach it remotely)",
              flush=True)

    def maybe_capture(self):
        """Issue one viewport capture if the interval has elapsed. Never raises."""
        if not self.enabled:
            return
        now = time.time()
        if now - self.t_last < self.interval:
            return
        self.t_last = now
        # Publish first: the capture issued last time has had a full interval to land, and a
        # failure below should still leave the previous frame on offer.
        if self.pending and os.path.exists(self.pending):
            self.ready, self.pending = self.pending, None
        try:
            from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport  # noqa: WPS433

            viewport = get_active_viewport()
            if viewport is None:
                return
            target = self.paths[self.idx]
            self.idx ^= 1
            capture_viewport_to_file(viewport, target)
            self.pending = target
        except Exception as exc:  # noqa: BLE001 — a broken view must never stop the sim
            LOG.warning("web view: capture failed, disabling (%s)", exc)
            self.enabled = False


def resolve_world(world_cfg):
    usd = world_cfg.get("usd_path")
    if usd and usd.startswith("assets://"):   # the Isaac asset library of the running Isaac version
        from isaacsim.storage.native import get_assets_root_path  # noqa: WPS433
        return get_assets_root_path() + "/" + usd[len("assets://"):]
    if usd:
        return usd
    preset = world_cfg.get("preset", "Curved Gridroom")
    if preset not in SIMULATION_ENVIRONMENTS:
        raise SystemExit(f"[launch] unknown world preset {preset!r}; options: {list(SIMULATION_ENVIRONMENTS)}")
    return SIMULATION_ENVIRONMENTS[preset]


def resolve_vehicle_usd(v_cfg):
    usd = v_cfg.get("usd_path")
    if usd:
        return usd
    model = v_cfg.get("model", "Iris")
    if model not in ROBOTS:
        raise SystemExit(f"[launch] unknown vehicle model {model!r}; options: {list(ROBOTS)}")
    return ROBOTS[model]


def keep_only_world_prims(patterns, root="/World/layout"):
    """Deactivate every top-level prim of the world asset whose name matches none of `patterns` (`world.keep_only`,
    fnmatch globs), e.g. the Warehouse's racks, pallets and signs, leaving its floor, walls and ceiling. A deactivated
    prim is gone from rendering, physics and scene queries. The override goes into the session's root layer.
    null / [] = the asset as authored.
    """
    if not patterns:
        return
    import fnmatch  # noqa: WPS433

    stage = omni.usd.get_context().get_stage()
    kept, dropped = 0, 0
    for prim in stage.GetPrimAtPath(root).GetChildren():
        if any(fnmatch.fnmatchcase(prim.GetName(), p) for p in patterns):
            kept += 1
        else:
            prim.SetActive(False)
            dropped += 1
    LOG.info("world prims: kept %d, deactivated %d (keep_only %s)", kept, dropped, list(patterns))


def drop_world_prims(patterns, root="/World/layout"):
    """Deactivate the prims of the world asset whose path below `root` matches one of `patterns` (`world.drop`, fnmatch
    globs, one glob per path segment, e.g. `SM_PillarPartA_*/SM_PillarPartA_9M/Section1`): parts inside a referenced
    asset, which keep_only (top-level names) cannot reach. null / [] = nothing dropped.
    """
    if not patterns:
        return
    import fnmatch  # noqa: WPS433

    stage = omni.usd.get_context().get_stage()
    for pattern in patterns:
        level = [stage.GetPrimAtPath(root)]
        for seg in pattern.strip("/").split("/"):
            level = [c for p in level for c in p.GetChildren() if fnmatch.fnmatchcase(c.GetName(), seg)]
        for prim in level:
            prim.SetActive(False)
        LOG.info("world prims: dropped %d matching %s", len(level), pattern)


def scale_world_lights(scale, root="/World/layout"):
    """Multiply the intensity of every UsdLux light in the world asset by `scale` (`world.light_scale`).

    Each world asset ships its own, arbitrary light calibration; this brings it to the renderer's fixed exposure
    (tonemapper ISO 100, 1/50 s, f/5, no auto-exposure) without touching the camera or the asset files. The override
    goes into the session's root layer. 1.0 / null = the asset as authored.
    """
    if scale is None or float(scale) == 1.0:
        return
    from pxr import Usd, UsdLux  # noqa: WPS433

    stage = omni.usd.get_context().get_stage()
    n = 0
    for prim in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if prim.HasAPI(UsdLux.LightAPI):
            attr = UsdLux.LightAPI(prim).GetIntensityAttr()
            if attr.Get() is not None:
                attr.Set(float(attr.Get()) * float(scale))
                n += 1
    LOG.info("world lights: %d intensities x %.3f", n, float(scale))


def set_ambient_light(intensity):
    """RTX global ambient fill (`world.ambient_light` -> /rtx/sceneDb/ambientLightIntensity, renderer default 0).

    Stands in for the indirect bounce a real room gets: lifts surfaces the world's lamps leave in shadow (a warehouse
    ceiling, corners) without pushing lit walls into clipping, which scaling the lamps cannot do. Applies to every
    camera (viewport, ZED twin). null = renderer default.
    """
    if intensity is None:
        return
    import carb  # noqa: WPS433

    carb.settings.get_settings().set_float("/rtx/sceneDb/ambientLightIntensity", float(intensity))
    LOG.info("ambient light %.2f", float(intensity))


def spawn_objects(objects):
    """Static test objects from the scenario (`world.objects`), e.g. a box to check ZED depth against.

    Each entry: {name, type: cuboid, position: [x,y,z] (centre, world ENU m), size: [sx,sy,sz] m,
    color: [r,g,b] 0-1}. Fixed (static colliders), so they show up in depth, cameras and physics.
    """
    import numpy as np  # noqa: WPS433
    from isaacsim.core.experimental.objects import Cube  # noqa: WPS433
    from pxr import UsdPhysics  # noqa: WPS433

    for i, o in enumerate(objects or []):
        kind = str(o.get("type", "cuboid"))
        if kind != "cuboid":
            raise SystemExit(f"[launch] world.objects[{i}]: unsupported type {kind!r} (cuboid only)")
        name = str(o.get("name", f"object_{i}"))
        pos = np.array([float(x) for x in o.get("position", [0.0, 0.0, 0.5])])
        size = np.array([float(x) for x in o.get("size", [1.0, 1.0, 1.0])])
        color = np.array([float(x) for x in o.get("color", [0.5, 0.5, 0.5])])
        path = f"/World/test_objects/{name}"
        Cube(path, sizes=1.0, colors=color.reshape(1, 3), positions=pos.reshape(1, 3), scales=size.reshape(1, 3))
        # No RigidBodyAPI = static collider (what 5.1's FixedCuboid was).
        UsdPhysics.CollisionAPI.Apply(omni.usd.get_context().get_stage().GetPrimAtPath(path))
        LOG.info("object %s: cuboid %s m at %s (faces x %.2f..%.2f, y %.2f..%.2f, z %.2f..%.2f)", name,
                 size.tolist(), pos.tolist(), *(v for a in range(3) for v in (pos[a] - size[a] / 2, pos[a] + size[a] / 2)))


PX4_PARAM_DIR = "docker/sim/px4"


def apply_px4_params(params):
    """Hand PX4 parameter files (docker/sim/px4/*.params) to PX4 SITL at boot.

    `params` is one name or a list, applied in order (a later file overrides an earlier one); a bare name
    like "collision_prevention" means docker/sim/px4/collision_prevention.params, anything else is a path
    (absolute, or relative to /workspace).

    PX4's posix rcS runs `param set <name> <value>` for every PX4_PARAM_<name> env var before
    any module starts, and Pegasus launches PX4 with this process's environment. So the
    reboot_required EKF2 params (EKF2_HGT_REF, EKF2_MAG_TYPE) take effect on the first boot:
    there is no push + reboot step, which SITL can't do anyway (Pegasus runs PX4 from a fresh
    temp dir each launch, so a saved param never survives). Applies to every PX4 instance.
    """
    if not params:
        return
    seen = {}
    for name in [params] if isinstance(params, str) else params:
        path = name if "/" in name or name.endswith(".params") else f"{PX4_PARAM_DIR}/{name}.params"
        path = path if os.path.isabs(path) else os.path.join("/workspace", path)
        if not os.path.isfile(path):
            raise SystemExit(f"[launch] px4 params file not found: {path} (px4.params in the scenario; files live in {PX4_PARAM_DIR}/)")
        with open(path) as f:
            for line in f:
                line = line.split("#", 1)[0].split()
                if line:  # "NAME VALUE MAV_PARAM_TYPE" (scripts/push_px4_params.py format)
                    if line[0] in seen and seen[line[0]][0] != line[1]:
                        LOG.warning("px4 param %s: %s (%s) overrides %s (%s)", line[0], line[1], name, *seen[line[0]])
                    seen[line[0]] = (line[1], name)
                    os.environ[f"PX4_PARAM_{line[0]}"] = line[1]
    LOG.info("px4 params from %s: %s", params, ", ".join(f"{k}={v[0]}" for k, v in seen.items()))


class SimClock:
    """Publish /clock (sim time) once per physics step (docs/interface-contract.md).

    PX4 SITL runs on sim time: Pegasus stamps every HIL_SENSOR with its accumulated physics time
    and PX4 sets its own clock from it. Everything ROS-side must run on the same clock
    (use_sim_time), or MAVLink timesync sees two clocks drifting apart at (1 - rtf) s/s, never
    converges, and PX4 stamps external-vision samples on arrival or with a stale offset.
    This is driven by the physics callback, not an OmniGraph tick: action graphs only
    evaluate on rendered frames (1 in `render_every` steps).
    """

    def __init__(self):
        from isaacsim.core.experimental.utils.app import enable_extension  # noqa: WPS433
        enable_extension("isaacsim.ros2.bridge")  # puts Isaac's bundled Jazzy rclpy on sys.path
        import rclpy  # noqa: WPS433
        from rclpy.qos import QoSProfile, ReliabilityPolicy  # noqa: WPS433
        from rosgraph_msgs.msg import Clock  # noqa: WPS433

        try:
            rclpy.init()
        except RuntimeError:  # already initialised (Pegasus ROS2Backend does the same)
            pass
        self.msg = Clock()
        self.node = rclpy.create_node("bisg_sim_clock")
        # Reliable keep-last-1: compatible with best-effort time-source readers and with ros2 CLI tools.
        self.pub = self.node.create_publisher(Clock, "/clock", QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE))
        self._cb = SimulationManager.register_callback(self.on_step, SimulationEvent.PHYSICS_POST_STEP)
        LOG.info("sim clock: publishing /clock every physics step (use_sim_time:=true on the ROS side)")

    def announce(self, config, world_cfg, world_usd):
        """Latched /sim/scenario: which scenario and world this sim run loaded (docs/interface-contract.md)."""
        import json  # noqa: WPS433
        from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy  # noqa: WPS433
        from std_msgs.msg import String  # noqa: WPS433

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.scenario_pub = self.node.create_publisher(String, "/sim/scenario", qos)
        doc = {"config": config, "world": None if world_cfg.get("usd_path") else world_cfg.get("preset"), "usd": world_usd}
        self.scenario_pub.publish(String(data=json.dumps(doc)))
        LOG.info("sim scenario: /sim/scenario %s", doc)

    def on_step(self, _step_size, _context=None):
        # Same base as IsaacReadSimulationTime, which stamps the ZED images/IMU/TF.
        self.msg.clock.sec, self.msg.clock.nanosec = divmod(int(round(SimulationManager.get_simulation_time() * 1e9)), 1_000_000_000)
        self.pub.publish(self.msg)


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.timeline = omni.timeline.get_timeline_interface()
        self.pg = PegasusInterface()
        # World settings are applied by initialize_world() (physics dt) and RenderingManager.set_dt (loop dt).
        # physics_dt drives the PX4 sensor/mavlink rate (Pegasus default 1/250 s) — changing it
        # changes flight behaviour, so it stays null unless a scenario opts in.
        world = cfg.get("world", {})
        if any(world.get(k) is not None for k in ("physics_dt", "rendering_dt", "physics_device")):
            self.pg.set_world_settings(physics_dt=world.get("physics_dt"),
                                       rendering_dt=world.get("rendering_dt"),
                                       device=world.get("physics_device"))
            LOG.info("world settings: %s", self.pg._world_settings)
        self.pg.initialize_world()
        RenderingManager.set_dt(float(self.pg._world_settings.get("rendering_dt", 1.0 / 60.0)))
        self.vehicles = []
        self.imu_feeders = []   # zed_sdk_rig.StreamImuFeeder, one per ZED (kept alive for their callbacks)
        self.stop = False
        self.web = WebView(WEB_PORT, WEB_INTERVAL) if WEB_VIEW else None

        world_cfg = cfg.get("world", {})
        world_usd = resolve_world(world_cfg)
        LOG.info("loading world %s", world_usd)
        self.pg.load_asset(world_usd, "/World/layout")   # synchronous (load_environment defers to the first update)
        phase("world asset referenced")
        keep_only_world_prims(world_cfg.get("keep_only"))
        drop_world_prims(world_cfg.get("drop"))
        scale_world_lights(world_cfg.get("light_scale"))
        set_ambient_light(world_cfg.get("ambient_light"))
        if world_cfg.get("add_ground_plane", False):
            from isaacsim.core.experimental.objects import GroundPlane  # noqa: WPS433
            GroundPlane("/World/bisg_ground", sizes=500.0, positions=[[0.0, 0.0, float(world_cfg.get("ground_z", 0.0))]])
            # 5.1 hid this plane (visible=False): it is only a collider under meshes that have none.
            from pxr import UsdGeom  # noqa: WPS433
            UsdGeom.Imageable(omni.usd.get_context().get_stage().GetPrimAtPath("/World/bisg_ground")).MakeInvisible()

        spawn_objects(world_cfg.get("objects"))

        px4_cfg = cfg.get("px4", {})
        apply_px4_params(px4_cfg.get("params", px4_cfg.get("params_file")))   # `params_file` = the old key
        for v in cfg.get("vehicles", []):
            self.spawn_vehicle(v, px4_cfg)

        phase("vehicles spawned")
        self.chase = []              # per-vehicle chase cameras -> /drone_N/chase/image (docker/sim/launcher/chase_cam.py)
        for v, veh in zip(cfg.get("vehicles", []), self.vehicles):
            cc = (v.get("sensors") or {}).get("chase_cam") or {}
            if cc.get("enabled", False):
                try:
                    from chase_cam import ChaseCam  # noqa: WPS433
                    self.chase.append(ChaseCam(veh, int(v.get("id", 0)), cc, RenderingManager.get_dt()))
                except Exception as exc:  # noqa: BLE001 — a view camera must never stop the sim
                    LOG.warning("could not start the chase camera of vehicle %s: %s", v.get("id", 0), exc)
        self.clock = SimClock() if cfg.get("app", {}).get("ros_clock", True) else None
        if self.clock:
            self.clock.announce(ARGS.config, world_cfg, world_usd)
        app_cfg = cfg.get("app", {})
        eye, target = app_cfg.get("viewport_eye"), app_cfg.get("viewport_target")
        follow_cfg = app_cfg.get("follow_cam") or {}
        self.follow = None
        if follow_cfg.get("enabled", False) and (not HEADLESS or STREAMING) and self.vehicles:
            try:   # Gazebo-style follow camera (docker/sim/launcher/follow_cam.py); replaces the fixed start view
                from follow_cam import FollowCam  # noqa: WPS433
                self.follow = FollowCam(self.vehicles, follow_cfg)
                eye = target = None
            except Exception as exc:  # noqa: BLE001
                LOG.warning("could not start the follow camera: %s", exc)
        if self.follow is None and not (eye and target):
            # Kit's default perspective camera sits ~hundreds of metres away (blank view until you zoom in):
            # frame the spawned vehicles instead. Set viewport_eye + viewport_target to pin a view.
            import numpy as np  # noqa: WPS433
            pts = np.array([[float(x) for x in v.get("position", [0.0, 0.0, 0.07])]
                            for v in cfg.get("vehicles", [])] or [[0.0, 0.0, 0.07]])
            centre = pts.mean(axis=0)
            spread = float(np.linalg.norm(pts - centre, axis=1).max())
            eye = centre + np.array([-2.5 - spread, -2.0 - spread, 1.8 + 0.5 * spread])
            target = centre + np.array([0.0, 0.0, 0.5])
        if (not HEADLESS or STREAMING) and app_cfg.get("viewport_hud", True):
            try:   # real-time factor next to Kit's FPS line (docker/sim/launcher/rtf_hud.py)
                import rtf_hud  # noqa: WPS433
                rtf_hud.install(SimulationManager.get_simulation_time)
            except Exception as exc:  # noqa: BLE001 — the HUD must never stop the sim
                LOG.warning("could not add the RTF line to the viewport HUD: %s", exc)
        if self.follow is None and (not HEADLESS or STREAMING):
            from isaacsim.core.rendering_manager import ViewportManager  # noqa: WPS433
            ViewportManager.set_camera_view("/OmniverseKit_Persp", eye=[float(x) for x in eye], target=[float(x) for x in target])
            LOG.info("viewport camera: eye %s -> target %s", [round(float(x), 2) for x in eye], [round(float(x), 2) for x in target])

    def spawn_vehicle(self, v, px4_cfg):
        vid = int(v.get("id", 0))
        mcfg = MultirotorConfig()
        backends = []

        mav = PX4MavlinkBackendConfig({
            "vehicle_id": vid,
            "px4_autolaunch": bool(px4_cfg.get("autolaunch", True)),
            "px4_dir": px4_cfg.get("px4_dir") or self.pg.px4_path,
            "px4_vehicle_model": px4_cfg.get("airframe") or self.pg.px4_default_airframe,
            "enable_lockstep": bool(px4_cfg.get("enable_lockstep", False)),
        })
        px4_backend = PX4MavlinkBackend(mav)
        backends.append(px4_backend)
        LOG.info("vehicle %d: PX4 SITL instance %d on tcp 4560+%d, MAV_SYS_ID %d, airframe %s",
                 vid, vid, vid, vid + 1, mav.px4_vehicle_model)

        ros2 = v.get("ros2", {})
        if ros2.get("enabled", False):
            from pegasus.simulator.logic.backends.ros2_backend import ROS2Backend  # noqa: WPS433
            backends.append(ROS2Backend(vehicle_id=vid + 1, config={
                "namespace": "drone_",           # Pegasus appends the id -> /drone_<id+1>/...
                "pub_state": ros2.get("pub_state", True),
                "pub_sensors": ros2.get("pub_sensors", False),
                "pub_graphical_sensors": ros2.get("pub_graphical_sensors", True),
                "sub_control": False,
            }))
            LOG.info("vehicle %d: ROS2 backend on namespace /drone_%d", vid, vid + 1)
        import range_flow  # noqa: WPS433  (ToF + optical flow into PX4, docs/range-flow.md)
        rf = range_flow.attach(v, px4_backend)
        if rf is not None:
            backends.append(rf)
            LOG.info("vehicle %d: downward ToF=%s optical flow=%s -> PX4 (DISTANCE_SENSOR / HIL_OPTICAL_FLOW)", vid, rf.tof_on, rf.flow_on)
        mcfg.backends = backends

        pos = [float(x) for x in v.get("position", [0.0, 0.0, 0.07])]
        quat = Rotation.from_euler("XYZ", [0.0, 0.0, float(v.get("yaw_deg", 0.0))], degrees=True).as_quat()
        prim = f"/World/drone_{vid + 1}"
        veh = Multirotor(prim, resolve_vehicle_usd(v), vid, pos, quat, config=mcfg)
        self.vehicles.append(veh)
        LOG.info("vehicle %d spawned at %s as %s", vid, pos, prim)

        zed = v.get("sensors", {}).get("zed", {})
        if zed.get("enabled", False):
            from zed_sdk_rig import attach_zed_sdk, publish_imu  # noqa: WPS433
            from zed_features import load_features  # noqa: WPS433
            from zed_sdk_rig import StreamImuFeeder  # noqa: WPS433
            rig = attach_zed_sdk(veh, vid, f"/drone_{vid + 1}", zed, pos, Rotation.from_quat(quat))
            # The streamed ZED has no usable sensor channel (docs/zed-sdk-sim.md): the sim publishes the contract's
            # imu/data itself, from a physics IMU on the vehicle body, unless zed.yaml switches it off.
            mount_all = [float(x) for x in zed.get("mount_xyz_rpy", [0.18, 0.0, -0.02, 0, 0, 0])]
            imu = publish_imu(f"{veh.prim_path}/body", f"/drone_{vid + 1}", mount_all[:3], float(zed.get("imu_rate", 200.0)),
                              publish=load_features(zed).on("sensors.publish_imu", True))
            if zed.get("stream_imu", True):   # high-rate IMU into the ZED stream (ingest_imu), for the SDK's IMU fusion
                r = mount_all[3:6]
                self.imu_feeders.append(StreamImuFeeder(imu, rig["port"], Rotation.from_euler("ZYX", r[::-1], degrees=True)))
            LOG.info("vehicle %d: ZED SDK twin attached; start the wrapper with ./bisg zed up", vid)

    def run(self):
        app_cfg = self.cfg.get("app", {})
        hb = int(app_cfg.get("heartbeat_steps", 0))
        exit_after = float(app_cfg.get("exit_after_s", 0) or 0)
        t0 = time.time()
        step = 0

        physics_dt = float(self.pg._world_settings.get("physics_dt", 1.0 / 250.0))
        # Cadence (Isaac 6.0): one simulation_app.update() per RenderingManager dt (= world.rendering_dt),
        # and Kit runs the physics sub-steps that fit in it (physics_dt each) — the render-per-N-steps
        # logic the 5.1 launcher needed for World.step(render=True) is built in now.
        # `step` below counts PHYSICS steps (SimulationManager), so heartbeat/perf lines keep their meaning.
        if not RENDER:
            LOG.warning("app.render=false: Isaac 6.0 has no World.step(render=False); the loop still calls "
                        "simulation_app.update() (viewport updates are disabled when headless, so rendering is mostly skipped)")
        LOG.info("loop cadence: 1 update per %.4fs (rendering_dt), physics_dt=%.4fs", RenderingManager.get_dt(), physics_dt)
        if self.web:
            self.web.start()
        self.timeline.play()
        phase("timeline.play, first update")
        simulation_app.update()
        phase("sim ready")
        print("[launch] sim ready", flush=True)
        t_hb = time.time()
        step_hb = SimulationManager.get_num_physics_steps()

        # `app.profile_s: N` — cProfile the loop for N wall seconds and log the top cumulative-time entries
        # (Python callbacks run from C++ show up too: Pegasus update_state, backends, graphs). docs/performance.md.
        prof_s = float(app_cfg.get("profile_s", 0) or 0)
        prof = None
        if prof_s:
            import cProfile  # noqa: WPS433
            prof = cProfile.Profile()
            prof.enable()
            t_prof = time.time()

        while simulation_app.is_running() and not self.stop:
            simulation_app.update()
            step = SimulationManager.get_num_physics_steps()
            if prof is not None and time.time() - t_prof > prof_s:
                import io, pstats  # noqa: WPS433,E401
                prof.disable()
                out = io.StringIO()
                st = pstats.Stats(prof, stream=out).sort_stats("cumulative")
                st.print_stats(45)
                LOG.info("profile (%.0f s, cumulative):\n%s", prof_s, out.getvalue())
                out = io.StringIO()
                pstats.Stats(prof, stream=out).sort_stats("tottime").print_stats(30)
                LOG.info("profile (%.0f s, own time):\n%s", prof_s, out.getvalue())
                prof = None
            if self.web:
                self.web.maybe_capture()
            if self.follow:
                self.follow.update()
            for cc in self.chase:
                cc.update()
            if hb and step - step_hb >= hb:
                # Real-time factor: >= 1.0 means the sim keeps up with wall clock.
                # `./bisg debug perf` reads these lines; see docs/performance.md.
                now = time.time()
                sps = (step - step_hb) / max(now - t_hb, 1e-6)
                t_hb, step_hb = now, step
                LOG.info("perf step %d %.0f steps/s rtf=%.2f", step, sps, sps * physics_dt)
                for i, veh in enumerate(self.vehicles):
                    try:
                        p = veh.state.position
                        LOG.info("step %d vehicle %d pos=[%.2f %.2f %.2f]", step, i, p[0], p[1], p[2])
                    except Exception:  # noqa: BLE001
                        pass
            if exit_after and (time.time() - t0) > exit_after:
                LOG.info("exit_after_s reached")
                break

        self.shutdown()

    def shutdown(self):
        if getattr(self, "_shut", False):
            return
        self._shut = True
        LOG.info("shutting down: stopping timeline, killing PX4, closing app")
        if getattr(self, "web", None) is not None and getattr(self.web, "server", None) is not None:
            try:
                self.web.server.shutdown()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.timeline.stop()
        except Exception:  # noqa: BLE001
            pass
        # Pegasus kills PX4 in the backend destructors; be explicit so no SITL survives.
        for veh in self.vehicles:
            for b in getattr(veh, "_backends", []) or []:
                tool = getattr(b, "px4_tool", None)
                if tool is not None:
                    try:
                        tool.kill_px4()
                    except Exception:  # noqa: BLE001
                        pass
        try:
            simulation_app.close()
        except Exception:  # noqa: BLE001
            pass
        LOG.info("bye")


def main():
    app = App(CFG)

    def _sig(signum, _frame):
        print(f"[launch] signal {signum} received, stopping", flush=True)
        app.stop = True

    # Kit may install its own handlers during startup; ours are registered after
    # SimulationApp exists so they win. SIGTERM is what `docker compose stop` sends.
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    try:
        app.run()
    finally:
        app.shutdown()


if __name__ == "__main__":
    main()
