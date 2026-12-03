"""docker/sim/px4/*.params are well formed, and scripts/push_px4_params.py (it also writes a real Pixracer) encodes them as
PX4 expects."""
import glob
import importlib
import os
import struct
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INT32, REAL32 = 6, 9


def load_module():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    try:
        import pymavlink  # noqa: F401
        stubs = {}
    except ImportError:             # only one constant is needed to import and test the pure functions
        mavutil = types.SimpleNamespace(mavlink=types.SimpleNamespace(MAV_PARAM_TYPE_REAL32=REAL32))
        stubs = {"pymavlink": types.SimpleNamespace(mavutil=mavutil)}
    with mock.patch.dict(sys.modules, stubs):
        return importlib.import_module("push_px4_params")


push = load_module()


class ParamFiles(unittest.TestCase):
    def test_every_file_parses_with_valid_names_types_and_values(self):
        files = glob.glob(os.path.join(ROOT, "docker", "sim", "px4", "*.params"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(os.path.basename(path)):
                rows = push.load_params(path)
                names = [n for n, _, _ in rows]
                self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [], "set twice in one file")
                for name, value, ptype in rows:
                    self.assertLessEqual(len(name), 16, f"{name}: PX4 names are at most 16 characters")
                    self.assertIn(ptype, (INT32, REAL32), name)
                    if ptype == INT32:
                        self.assertEqual(value, int(value), f"{name} is INT32")

    def test_int32_travels_as_its_bit_pattern(self):
        for v in (0, 1, 15, -1000):
            self.assertEqual(struct.pack(">f", push.encode(v, INT32)), struct.pack(">i", v), v)
        self.assertEqual(push.encode(-1.5, REAL32), -1.5)


if __name__ == "__main__":
    unittest.main()
