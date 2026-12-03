import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import vela_scheduler  # noqa: E402


class SchedulerInstallTests(unittest.TestCase):
    def test_create_task_uses_pythonw_and_pyw(self):
        with patch.object(vela_scheduler, "pythonw_path",
                          return_value=Path(r"C:\Python311\pythonw.exe")), \
                patch.object(vela_scheduler, "run_command",
                             return_value={"code": 0}) as runner:
            result = vela_scheduler.create_task("VelaGuard", "guard", 5)
        self.assertEqual(result["code"], 0)
        arguments = runner.call_args.args[0]
        self.assertEqual(arguments[:5], ["schtasks", "/Create", "/TN",
                                         "VelaGuard", "/TR"])
        action = arguments[5]
        self.assertIn("pythonw.exe", action)
        self.assertIn("vela_task.pyw", action)
        self.assertIn("guard", action)
        self.assertNotIn(".cmd", action)

    def test_install_creates_one_hidden_task_per_job(self):
        with patch.object(vela_scheduler, "pythonw_path",
                          return_value=Path(r"C:\Python311\pythonw.exe")), \
                patch.object(vela_scheduler, "write_manual_wrappers",
                             return_value={"guard": "manual.cmd",
                                           "daily": "manual.cmd"}), \
                patch.object(vela_scheduler, "run_command",
                             return_value={"code": 0}) as runner:
            result = vela_scheduler.install("24579313626")
        self.assertEqual(result["pythonw"], r"C:\Python311\pythonw.exe")
        actions = [call.args[0][5] for call in runner.call_args_list
                   if call.args[0][:2] == ["schtasks", "/Create"]]
        self.assertEqual(len(actions), len(vela_scheduler.TASKS))
        for action in actions:
            self.assertIn("pythonw.exe", action)
            self.assertIn("vela_task.pyw", action)
            self.assertNotIn(".cmd", action)
        self.assertTrue(any("keepalive" in action for action in actions))
        self.assertTrue(any("sweep" in action for action in actions))


if __name__ == "__main__":
    unittest.main()
