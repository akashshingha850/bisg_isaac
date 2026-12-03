"""./bisg bag and the ros tool switches (scripts/ros_bag.py, scripts/ros_tools.py)."""
import os
import re
import shlex
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ros_bag  # noqa: E402
import ros_tools  # noqa: E402

ZED = "/drone_1/zed/zed_node"
RAW = [f"{ZED}/left/color/rect/image", f"{ZED}/depth/depth_registered", f"{ZED}/confidence/confidence_map",
       f"{ZED}/point_cloud/cloud_registered"]


def recorded(name, topic):
    """Would `ros2 bag record` with this profile take the topic?"""
    argv = shlex.split(ros_bag.command(ros_bag.load(), name, "/tmp/out"))
    inc = "-a" in argv or re.search(argv[argv.index("-e") + 1], topic)
    exc = "--exclude-regex" in argv and re.search(argv[argv.index("--exclude-regex") + 1], topic)
    return bool(inc and not exc)


class Bag(unittest.TestCase):
    def test_no_profile_records_raw_images_depth_or_clouds(self):
        for name in ros_bag.load()["profiles"]:
            for topic in RAW:
                self.assertFalse(recorded(name, topic), f"profile {name} records {topic}")

    def test_flight_has_the_state_and_vision_adds_the_compressed_image(self):
        for topic in ("/clock", "/drone_1/mavros/local_position/pose", f"{ZED}/odom"):
            self.assertTrue(recorded("flight", topic), topic)
            self.assertTrue(recorded("vision", topic), topic)
        jpeg = f"{ZED}/left/color/rect/image/compressed"
        self.assertEqual((recorded("flight", jpeg), recorded("vision", jpeg)), (False, True))

    def test_include_loop_is_an_error(self):
        with self.assertRaisesRegex(SystemExit, "include loop"):
            ros_bag.regex_of({"a": {"include": ["b"]}, "b": {"include": ["a"]}}, "a")


class Switches(unittest.TestCase):
    def flip(self, module, args):
        """on, off, on on a copy of the yaml: only the one switch line may change."""
        with tempfile.TemporaryDirectory() as d:
            copy = shutil.copy(module.FILE, d)
            with open(copy) as f:
                before = f.read().splitlines()
            with mock.patch.object(module, "FILE", copy):
                for state in ("on", "off", "on"):
                    module.main([*args, state])
            with open(copy) as f:
                after = f.read().splitlines()
        self.assertEqual(len(before), len(after))
        changed = [(a, b) for a, b in zip(before, after) if a != b]
        self.assertLessEqual(len(changed), 1, changed)
        for a, b in changed:
            self.assertEqual(a.replace("false", "true"), b)

    def test_bag_set_changes_only_the_switch(self):
        self.flip(ros_bag, ["set"])

    def test_tool_set_changes_only_that_switch(self):
        self.flip(ros_tools, ["set", next(iter(ros_tools.load()))])


if __name__ == "__main__":
    unittest.main()
