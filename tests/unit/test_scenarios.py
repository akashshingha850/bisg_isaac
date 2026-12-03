"""Every scenario file loads and points at files that exist; extends / locator rules of docker/sim/launcher/launch.py."""
import ast
import glob
import os
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SIM = os.path.join(ROOT, "docker", "sim")


def launcher_functions(*names):
    """launch.py starts Isaac on import: compile only these pure functions out of its source."""
    path = os.path.join(SIM, "launcher", "launch.py")
    with open(path) as f:
        tree = ast.parse(f.read())
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(tree.body) == len(names), f"launch.py no longer defines all of {names}"
    scope = {"os": os, "yaml": yaml}
    exec(compile(tree, path, "exec"), scope)
    return [scope[n] for n in names]


_, load_scenario, apply_paths = launcher_functions("expand_locator", "load_scenario", "apply_paths")


class ScenarioFiles(unittest.TestCase):
    def test_every_scenario_loads_with_vehicles_params_and_models(self):
        files = glob.glob(os.path.join(SIM, "configs", "*.yaml")) + [os.path.join(SIM, n) for n in ("sim.yaml", "outdoor.yaml")]
        self.assertGreater(len(files), 5)
        files.remove(os.path.join(SIM, "configs", "raptor_scenario.yaml"))      # base only: sim.yaml adds the vehicle
        for path in files:
            with self.subTest(os.path.relpath(path, ROOT)):
                cfg = apply_paths(load_scenario(path))
                self.assertTrue(cfg.get("vehicles"), "no vehicles")
                ids = [v["id"] for v in cfg["vehicles"]]
                self.assertEqual(len(ids), len(set(ids)), f"duplicate vehicle ids {ids}")
                params = (cfg.get("px4") or {}).get("params") or []
                for name in [params] if isinstance(params, str) else params:
                    if "/" not in name and not name.endswith(".params"):
                        self.assertTrue(os.path.isfile(os.path.join(SIM, "px4", f"{name}.params")), f"px4 params '{name}'")
                for v in cfg["vehicles"]:
                    usd = v.get("usd_path")
                    if usd and usd.startswith(SIM):
                        self.assertTrue(os.path.isfile(usd), usd)


class Merge(unittest.TestCase):
    def load(self, **files):
        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                with open(os.path.join(d, f"{name}.yaml"), "w") as f:
                    f.write(text)
            return load_scenario(os.path.join(d, "top.yaml"))

    def test_extends_deep_merges_later_wins_and_replaces_lists(self):
        cfg = self.load(a="app: {headless: false, render: true}\nl: [1, 2]", b="app: {render: false}",
                        top="extends: [a.yaml, b.yaml]\nl: [3]")
        self.assertEqual(cfg, {"app": {"headless": False, "render": False}, "l": [3]})

    def test_locator_keys_win_over_the_scenario(self):
        cfg = self.load(base="world: {preset: X, physics_dt: 0.01}\npx4: {params: [iris], airframe: a}",
                        top="scenario: base.yaml\nworld: Warehouse\npx4_params: [raptor]\nlight_scale: 0.5")
        self.assertEqual(cfg["world"], {"preset": "Warehouse", "usd_path": None, "physics_dt": 0.01, "light_scale": 0.5})
        self.assertEqual(cfg["px4"], {"params": ["raptor"], "airframe": "a"})

    def test_spawn_and_drone_model_apply_to_the_vehicles(self):
        cfg = apply_paths({"paths": {"drone": "/d.usd", "spawn": {"position": [1, 2, 3]}},
                           "vehicles": [{"id": 0, "yaw_deg": 5}, {"id": 1, "usd_path": "/own.usd"}]})
        self.assertEqual([v["usd_path"] for v in cfg["vehicles"]], ["/d.usd", "/own.usd"])
        self.assertEqual((cfg["vehicles"][0]["position"], cfg["vehicles"][0]["yaw_deg"]), ([1, 2, 3], 5))


if __name__ == "__main__":
    unittest.main()
