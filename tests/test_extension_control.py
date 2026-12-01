import json
import tempfile
import unittest
from pathlib import Path

import extension_control
import skills_library_legacy


class ExtensionControlTests(unittest.TestCase):
    def test_persisted_mode_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "mode.json")
            ctl = extension_control.ExtensionControl(path=path)
            self.assertTrue(ctl.enabled())
            self.assertTrue(ctl.set_enabled(False)["changed"])
            self.assertFalse(extension_control.ExtensionControl(path=path).enabled())
            self.assertTrue(ctl.set_enabled(True)["changed"])
            self.assertEqual(ctl.snapshot()["mode"]["revision"], 2)

    def test_corrupt_mode_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mode.json"
            path.write_text('{"enabled":"false"}', encoding="utf-8")
            ctl = extension_control.ExtensionControl(path=str(path))
            self.assertFalse(ctl.enabled())
            self.assertIn("could not be read", ctl.snapshot()["connection"]["error"])

    def test_queued_task_cancel_and_running_task_drain(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctl = extension_control.ExtensionControl(path=str(Path(tmp) / "mode.json"))
            ws = object()
            ctl.connect_client(ws)
            queued = ctl.enqueue_task(ws, "queued-id", "execute_luau")
            running = ctl.enqueue_task(ws, "running-id", "multi_edit")
            self.assertTrue(ctl.begin_task(running))
            ctl.set_enabled(False)
            cancelled = ctl.cancel_queued_tasks()
            self.assertEqual(len(cancelled), 1)
            self.assertFalse(ctl.begin_task(queued))
            states = {t["tool"]: t["state"] for t in ctl._tasks.values()}
            self.assertEqual(states["execute_luau"], "cancelled")
            self.assertEqual(states["multi_edit"], "draining")
            self.assertNotIn("queued-id", json.dumps(ctl.snapshot()))

    def test_legacy_library_is_preserved_and_discoverable(self):
        catalog = skills_library_legacy.LIBRARY.catalog()
        self.assertEqual(len(catalog), 70)
        names = {s["name"] for s in catalog}
        self.assertIn("game-ai", names)
        tools = {t["name"] for t in skills_library_legacy.TOOL_SPECS}
        self.assertEqual(tools, {"list_skills", "load_skill", "search_skills"})


if __name__ == "__main__":
    unittest.main()
