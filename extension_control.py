# SPDX-License-Identifier: GPL-3.0-or-later
"""Persistent Extension Mode plus runtime heartbeat/task state.

The dashboard agent and browser extension are separate execution paths. This
controller gates only extension-originated bridge mutations; the local Studio
API agent remains available while Extension Mode is OFF.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_STATE_PATH = os.path.join(HERE, "data", "extension_control.json")
HEARTBEAT_TIMEOUT_SEC = 30
_ALLOWED_PROVIDERS = {
    "claude": "Claude",
    "deepseek": "DeepSeek",
    "chatgpt": "ChatGPT",
    "gemini": "Gemini",
    "aistudio": "Google AI Studio",
    "grok": "Grok",
    "mistral": "Mistral Le Chat",
    "kimi": "Kimi",
    "glm": "GLM",
    "qwen": "Qwen",
    "arena": "Arena",
    "meta_ai": "Meta AI",
    "meta": "Meta AI",
}
_SAFE_TOOL_NAME = re.compile(r"[^A-Za-z0-9_./:-]")


def _safe_message(value, limit=180):
    text = str(value or "")
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+", r"\1[redacted]", text)
    text = re.sub(r"(?i)(api[_ -]?key[\"']?\s*[:=]\s*)[^,;\s}\"]+", r"\1[redacted]", text)
    text = re.sub(r"(?i)\b(?:nvapi|sk|AIza)[-_][A-Za-z0-9_-]{10,}", "[credential]", text)
    text = re.sub(r"(https?://[^\s?#]+)\?[^\s#]+", r"\1?[redacted]", text)
    text = re.sub(r"[\r\n\t]+", " ", text)
    return text[:limit]


def _utc(ts=None):
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_provider(value):
    key = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _ALLOWED_PROVIDERS.get(key, "Unknown" if key else None)


def _atomic_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".extension-control-", suffix=".tmp", dir=parent)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            fd = -1
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        if os.name == "posix":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


class ExtensionControl:
    """Thread-safe durable mode and ephemeral extension connection/task state."""

    def __init__(self, path=None, heartbeat_timeout=HEARTBEAT_TIMEOUT_SEC, default_enabled=True):
        self.path = path or DEFAULT_STATE_PATH
        self.heartbeat_timeout = int(heartbeat_timeout)
        self._lock = threading.RLock()
        self._clients = {}
        self._tasks = {}
        self._activity = []
        self._last_heartbeat = None
        self._last_disconnect = None
        self._last_error = None
        self._last_connection_status = "disconnected"
        self._last_mode_change = None
        self._revision = 0
        self._enabled = bool(default_enabled)
        self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or type(data.get("enabled")) is not bool:
                raise ValueError("invalid Extension Mode settings")
            revision = data.get("revision", 0)
            if type(revision) is not int or revision < 0:
                raise ValueError("invalid Extension Mode revision")
            changed_at = data.get("changed_at")
            if changed_at is not None and not isinstance(changed_at, str):
                raise ValueError("invalid Extension Mode timestamp")
            self._enabled = data["enabled"]
            self._revision = revision
            self._last_mode_change = changed_at[:40] if changed_at else None
        except FileNotFoundError:
            pass
        except Exception:
            # A missing file preserves the backward-compatible ON default. A
            # corrupt or structurally invalid file fails closed so an earlier
            # OFF choice is not silently overridden by an unreadable preference.
            self._enabled = False
            self._last_error = "Extension Mode settings could not be read; Extension Mode is OFF until confirmed."

    def _persist_locked(self, enabled, revision, changed_at):
        _atomic_json(self.path, {
            "schema": 1,
            "enabled": bool(enabled),
            "revision": int(revision),
            "changed_at": changed_at,
        })

    def enabled(self):
        with self._lock:
            return self._enabled

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("enabled must be a JSON boolean")
        with self._lock:
            if enabled == self._enabled:
                return {"changed": False, **self._snapshot_locked()}
            revision = self._revision + 1
            changed_at = _utc()
            # Persist before changing the live value. A disk error must not report
            # success while leaving persistence and enforcement out of sync.
            self._persist_locked(enabled, revision, changed_at)
            self._enabled = enabled
            self._revision = revision
            self._last_mode_change = changed_at
            self._record_locked("mode_enabled" if enabled else "mode_disabled", "Extension Mode turned " + ("ON" if enabled else "OFF"))
            return {"changed": True, **self._snapshot_locked()}

    def connect_client(self, ws, peer="local"):
        now = time.time()
        with self._lock:
            self._last_connection_status = "connecting"
            self._clients[ws] = {
                "status": "connecting",
                "peer": "loopback" if peer in ("127.0.0.1", "::1", "localhost") else "local",
                "connected_at": _utc(now),
                "connected_ts": now,
                "last_heartbeat": None,
                "last_heartbeat_ts": 0.0,
                "provider": None,
                "version": None,
                "client_id": None,
                "error": None,
            }
            self._record_locked("extension_connecting", "Browser extension WebSocket accepted; awaiting heartbeat")

    def heartbeat(self, ws, metadata):
        if not isinstance(metadata, dict):
            raise ValueError("heartbeat metadata must be an object")
        now = time.time()
        provider = _safe_provider(metadata.get("provider"))
        version = str(metadata.get("version") or "")[:24]
        client_id = str(metadata.get("client_id") or "")[:48]
        with self._lock:
            client = self._clients.get(ws)
            if client is None:
                client = {
                    "status": "connecting", "peer": "local", "connected_at": _utc(now),
                    "connected_ts": now, "last_heartbeat": None, "last_heartbeat_ts": 0.0,
                    "provider": None, "version": None, "client_id": None, "error": None,
                }
                self._clients[ws] = client
            old_provider = client.get("provider")
            self._last_connection_status = "connected"
            client.update({
                "status": "connected",
                "last_heartbeat": _utc(now),
                "last_heartbeat_ts": now,
                "provider": provider,
                "version": version or None,
                "client_id": client_id or None,
                "error": None,
            })
            self._last_heartbeat = client["last_heartbeat"]
            self._last_error = None
            if old_provider != provider:
                self._record_locked("provider_changed", "Active browser provider: " + (provider or "none"))
            return self._snapshot_locked()

    def client_error(self, ws, message):
        safe = _safe_message(message or "Extension connection error")
        with self._lock:
            self._last_connection_status = "error"
            client = self._clients.get(ws)
            if client is not None:
                client["status"] = "error"
                client["error"] = safe
            self._last_error = safe
            self._record_locked("connection_error", safe)
            return self._snapshot_locked()

    def disconnect_client(self, ws, reason=None):
        with self._lock:
            client = self._clients.pop(ws, None)
            if client is None:
                return self._snapshot_locked()
            now = time.time()
            self._last_disconnect = _utc(now)
            close_reason = _safe_message(reason or "", 100)
            was_error = client.get("status") == "error" or "heartbeat timeout" in close_reason.lower()
            self._last_connection_status = "error" if was_error else "disconnected"
            if was_error and client.get("error"):
                self._last_error = client["error"]
            # Keep the last heartbeat available for diagnostics even after close.
            if client.get("last_heartbeat"):
                self._last_heartbeat = client["last_heartbeat"]
            text = "Browser extension disconnected"
            if reason:
                text += ": " + str(reason)[:100]
            self._record_locked("extension_disconnected", text)
            for item in self._tasks.values():
                if item.get("ws") is ws and item["state"] == "queued":
                    item["state"] = "cancelled"
                    item["ended_at"] = _utc(now)
                elif item.get("ws") is ws and item["state"] in ("running", "draining"):
                    item["cancel_requested"] = True
                    item["state"] = "draining"
            return self._snapshot_locked()

    def stale_clients(self, now=None):
        now = time.time() if now is None else float(now)
        stale = []
        with self._lock:
            for ws, client in self._clients.items():
                last = client.get("last_heartbeat_ts") or client.get("connected_ts", 0)
                if client.get("status") != "error" and now - last > self.heartbeat_timeout:
                    self._last_connection_status = "error"
                    client["status"] = "error"
                    client["error"] = "Extension heartbeat timed out"
                    self._last_error = client["error"]
                    self._record_locked("heartbeat_timeout", client["error"])
                    stale.append(ws)
        return stale

    def enqueue_task(self, ws, rid, name):
        key = (id(ws), str(rid))
        safe_name = _safe_message(_SAFE_TOOL_NAME.sub("", str(name or "unknown")), 80) or "unknown"
        with self._lock:
            if not self._enabled:
                return None
            self._tasks[key] = {
                "key": key,
                "ws": ws,
                "request_id": str(rid),
                "tool": safe_name,
                "state": "queued",
                "queued_at": _utc(),
                "started_at": None,
                "ended_at": None,
                "cancel_requested": False,
            }
            return key

    def begin_task(self, key):
        with self._lock:
            item = self._tasks.get(key)
            if item is None or item["state"] != "queued" or not self._enabled:
                if item and item["state"] == "queued":
                    item["state"] = "cancelled"
                    item["ended_at"] = _utc()
                return False
            item["state"] = "running"
            item["started_at"] = _utc()
            self._record_locked("tool_started", "Extension tool started: " + item["tool"])
            return True

    def mark_task_draining_if_disabled(self, key):
        with self._lock:
            item = self._tasks.get(key)
            if item is None:
                return False
            if not self._enabled:
                item["state"] = "cancelled"
                item["cancel_requested"] = True
                item["ended_at"] = _utc()
                return False
            return True

    def finish_task(self, key, ok, error=None):
        with self._lock:
            item = self._tasks.get(key)
            if item is None:
                return
            item["state"] = "completed" if ok else "error"
            item["ended_at"] = _utc()
            item["cancel_requested"] = bool(item.get("cancel_requested"))
            if error:
                safe = _safe_message(error)
                self._last_error = safe
                self._record_locked("tool_error", "Extension tool error: " + safe)
            else:
                self._record_locked("tool_completed", "Extension tool completed: " + item["tool"])
            # Keep a bounded recent ledger for dashboard activity while avoiding
            # an unbounded per-session request history.
            if len(self._tasks) > 100:
                for old_key, old in list(self._tasks.items()):
                    if old["state"] in ("completed", "error", "cancelled"):
                        self._tasks.pop(old_key, None)
                        if len(self._tasks) <= 80:
                            break

    def cancel_queued_tasks(self):
        """Return queued records cancelled by OFF; mark active work to drain."""
        cancelled = []
        with self._lock:
            for item in self._tasks.values():
                if item["state"] == "queued":
                    item["state"] = "cancelled"
                    item["ended_at"] = _utc()
                    item["cancel_requested"] = True
                    cancelled.append({"ws": item["ws"], "request_id": item["request_id"], "tool": item["tool"]})
                elif item["state"] == "running":
                    item["state"] = "draining"
                    item["cancel_requested"] = True
            return cancelled

    def _record_locked(self, kind, message):
        self._activity.append({"ts": _utc(), "kind": _safe_message(kind, 40), "message": _safe_message(message)})
        self._activity = self._activity[-80:]

    def record_activity(self, kind, message):
        with self._lock:
            self._record_locked(kind, message)

    def _snapshot_locked(self):
        now = time.time()
        clients = list(self._clients.values())
        for client in clients:
            last = client.get("last_heartbeat_ts") or client.get("connected_ts", 0)
            if client.get("status") == "connected" and now - last > self.heartbeat_timeout:
                client["status"] = "error"
                client["error"] = "Extension heartbeat timed out"
                self._last_error = client["error"]
        if any(c["status"] == "error" for c in clients):
            conn_status = "error"
        elif any(c["status"] == "connected" for c in clients):
            conn_status = "connected"
        elif clients:
            conn_status = "connecting"
        else:
            conn_status = "error" if self._last_connection_status == "error" else "disconnected"
        latest = max(clients, key=lambda c: c.get("last_heartbeat_ts", 0), default=None)
        tasks = []
        for item in self._tasks.values():
            public = {k: v for k, v in item.items() if k not in ("key", "ws", "request_id")}
            if item["state"] in ("queued", "running", "draining"):
                tasks.append(public)
        return {
            "mode": {
                "enabled": self._enabled,
                "changed_at": self._last_mode_change,
                "revision": self._revision,
            },
            "connection": {
                "status": conn_status,
                "connected_clients": len([c for c in clients if c["status"] == "connected"]),
                "active_provider": latest.get("provider") if latest else None,
                "extension_version": latest.get("version") if latest else None,
                "last_heartbeat": latest.get("last_heartbeat") if latest else self._last_heartbeat,
                "last_disconnect": self._last_disconnect,
                "error": next((c.get("error") for c in clients if c.get("error")), None) or self._last_error,
            },
            "tasks": sorted(tasks, key=lambda x: x.get("queued_at") or ""),
            "queue_count": sum(1 for t in tasks if t["state"] == "queued"),
            "active_count": sum(1 for t in tasks if t["state"] in ("running", "draining")),
            "activity": list(self._activity),
        }

    def snapshot(self):
        with self._lock:
            return self._snapshot_locked()


CONTROL = ExtensionControl()
