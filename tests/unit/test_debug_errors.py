"""./bisg debug errors: keeps error lines, drops the rest, and survives a clean container. A fake `docker` stands in."""
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAKE = r"""#!/bin/sh
case "$1" in
  ps) printf 'bisg-bad\nbisg-clean\n';;
  inspect) echo "exited exit=1";;
  logs) [ "$2" = bisg-bad ] && printf '%s\n' '[launch] INFO sim ready' 'ERROR [commander] arm denied' \
        '2026 [Error] [omni] boom' 'Traceback (most recent call last):' 'ValueError: bad' 'errors: 0' || echo 'all good';;
esac
"""


class DebugErrors(unittest.TestCase):
    def test_filters_each_container(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "docker")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, 0o755)
            r = subprocess.run([os.path.join(ROOT, "bisg"), "debug", "errors", "10"], capture_output=True, text=True,
                               env=dict(os.environ, PATH=f"{d}:{os.environ['PATH']}"), timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bisg-bad [exited exit=1] 4 error lines", r.stdout)
        self.assertIn("bisg-clean [exited exit=1] 0 error lines", r.stdout)
        for kept in ("arm denied", "boom", "Traceback", "ValueError: bad"):
            self.assertIn(kept, r.stdout)
        for dropped in ("sim ready", "errors: 0", "all good"):
            self.assertNotIn(dropped, r.stdout)


if __name__ == "__main__":
    unittest.main()
