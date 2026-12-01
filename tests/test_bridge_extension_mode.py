import asyncio
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import extension_control

try:
    import websockets  # noqa: F401
except ImportError:
    ws_stub = types.ModuleType("websockets")

    class ConnectionClosed(Exception):
        pass

    ws_stub.ConnectionClosed = ConnectionClosed
    ws_stub.serve = lambda *args, **kwargs: None
    sys.modules["websockets"] = ws_stub

import bridge


class FakeWebSocket:
    def __init__(self, incoming):
        self.incoming = iter(incoming)
        self.sent = []
        self.remote_address = ("127.0.0.1", 55321)

    async def send(self, message):
        self.sent.append(json.loads(message))

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self.incoming)
        except StopIteration:
            raise StopAsyncIteration


class BridgeExtensionModeTests(unittest.IsolatedAsyncioTestCase):
    async def test_bridge_itself_rejects_tool_work_when_mode_is_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctl = extension_control.ExtensionControl(path=str(Path(tmp) / "mode.json"))
            ctl.set_enabled(False)
            ws = FakeWebSocket([json.dumps({
                "type": "call_tool", "id": "never-forward", "name": "execute_luau",
                "arguments": {"code": "print('must not run')"},
            })])
            old_ctl, old_clients = bridge.EXTENSION_CONTROL, bridge.clients
            bridge.EXTENSION_CONTROL, bridge.clients = ctl, set()
            try:
                with mock.patch.object(bridge, "probe_studio", return_value={"app": False, "place": False}), \
                     mock.patch.object(bridge, "_roblox_studio_app_running", return_value=False):
                    await bridge.handler(ws)
            finally:
                bridge.EXTENSION_CONTROL, bridge.clients = old_ctl, old_clients
            connected = next(m for m in ws.sent if m.get("type") == "connected")
            blocked = next(m for m in ws.sent if m.get("type") == "tool_result")
            self.assertFalse(connected["extension_control"]["mode"]["enabled"])
            self.assertFalse(blocked["ok"])
            self.assertEqual(blocked["kind"], "extension_mode_off")
            self.assertEqual(ctl.snapshot()["active_count"], 0)


if __name__ == "__main__":
    unittest.main()
