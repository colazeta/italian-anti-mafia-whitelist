"""Check the real schedule and command used by the national acquisition workflow."""

import os
import re
import subprocess
import unittest
from pathlib import Path

WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github/workflows/prefecture-robots.yml"
).read_text()


class RobotCadenceTest(unittest.TestCase):
    def test_scheduled_and_explicit_full_reads(self):
        schedules = re.findall(r"^    - cron: '([^']+)'$", WORKFLOW, re.MULTILINE)
        self.assertCountEqual(schedules, ["17 4 * * 0", "17 4 * * 1-6", "17 16 * * *"])
        self.assertIn("SCHEDULE: ${{ github.event.schedule }}", WORKFLOW)
        rule = WORKFLOW.split("# Weekly full-byte verification", 1)[1].splitlines()[1]
        for trigger, force, expected in [
            ("17 4 * * 0", "false", "--force"),
            ("17 4 * * 1-6", "false", ""),
            ("17 16 * * *", "false", ""),
            ("", "false", ""),
            ("", "true", "--force"),
        ]:
            with self.subTest(trigger=trigger, force=force):
                flags = subprocess.check_output(
                    ["bash", "-euc", "args=()\n" + rule + '\nprintf %s "${args[@]}"'],
                    env={**os.environ, "SCHEDULE": trigger, "FORCE": force},
                    text=True,
                )
                self.assertEqual(flags, expected)
