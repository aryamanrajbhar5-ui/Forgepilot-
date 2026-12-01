// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise bridge-to-extension mode synchronization and client-side request gates.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const backgroundSource = fs.readFileSync(path.join(__dirname, "background.js"), "utf8");
const coreSource = fs.readFileSync(path.join(__dirname, "core/main.js"), "utf8");
const sockets = [];
const runtimeMessages = [];
const tabMessages = [];
const runtimeListeners = [];
let timerId = 0;

class MockWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 3;

  constructor(url) {
    this.url = url;
    this.readyState = MockWebSocket.CONNECTING;
    this.sent = [];
    sockets.push(this);
  }

  send(raw) {
    if (this.readyState !== MockWebSocket.OPEN) throw new Error("socket is not open");
    this.sent.push(JSON.parse(raw));
  }

  open() {
    this.readyState = MockWebSocket.OPEN;
    if (this.onopen) this.onopen();
  }

  receive(message) {
    if (this.onmessage) this.onmessage({ data: JSON.stringify(message) });
  }

  close(code = 1000, reason = "") {
    this.readyState = MockWebSocket.CLOSED;
    if (this.onclose) this.onclose({ code, reason });
  }
}

const chatTabs = [{ id: 7, url: "https://chatgpt.com/" }];
const chrome = {
  runtime: {
    lastError: null,
    onMessage: { addListener(fn) { runtimeListeners.push(fn); } },
    onStartup: { addListener() {} },
    onInstalled: { addListener() {} },
    getManifest() { return { version: "1.7.7" }; },
    sendMessage(message) {
      runtimeMessages.push(message);
      return Promise.resolve();
    },
  },
  tabs: {
    query(query, callback) {
      queueMicrotask(() => callback(query && query.active ? chatTabs : chatTabs));
    },
    sendMessage(tabId, message) {
      tabMessages.push({ tabId, message });
      return Promise.resolve();
    },
  },
};

const context = vm.createContext({
  chrome,
  WebSocket: MockWebSocket,
  URL,
  crypto: { randomUUID: () => "test-extension-client" },
  console: { log() {}, warn() {}, error() {} },
  setTimeout: () => ++timerId,
  clearTimeout() {},
  setInterval: () => ++timerId,
  clearInterval() {},
});
vm.runInContext(backgroundSource, context, { filename: "background.js" });

const flush = () => new Promise((resolve) => setImmediate(resolve));
function extensionSnapshot(enabled, revision) {
  return {
    mode: { enabled, revision, changed_at: "2026-11-12T00:00:00Z" },
    connection: {
      status: "connected", connected_clients: 1,
      active_provider: "ChatGPT", extension_version: "1.7.7",
      last_heartbeat: "2026-11-12T00:00:00Z", last_disconnect: null, error: null,
    },
    tasks: [], queue_count: 0, active_count: 0, activity: [],
  };
}

function sendRuntimeMessage(message) {
  return new Promise((resolve) => {
    const keepChannelOpen = runtimeListeners[0](message, {}, resolve);
    assert.equal(keepChannelOpen, true, "background must keep its async response channel open");
  });
}

(async () => {
  assert.equal(sockets.length, 1, "service worker should open one bridge socket");
  const socket = sockets[0];
  assert.equal(socket.url, "ws://127.0.0.1:17613");
  socket.open();
  await flush();
  assert.ok(socket.sent.some((m) => m.type === "extension_heartbeat"), "worker must publish a heartbeat");

  // A reconnecting worker learns the persisted setting from the bridge's normal
  // initial status frame, then forwards it to the provider content script.
  socket.receive({
    type: "connected", mcp_alive: true,
    extension_control: extensionSnapshot(false, 4),
  });
  await flush();
  assert.ok(tabMessages.some((entry) =>
    entry.message.type === "zs-extension-mode" && entry.message.extension.mode.enabled === false
  ), "bridge mode OFF must synchronize into the open chat tab");
  const status = runtimeMessages.slice().reverse().find((m) => m.type === "zs-status");
  assert.equal(status.extension_mode.enabled, false);
  assert.equal(status.extension_connection.active_provider, "ChatGPT");
  assert.equal(status.extension_connection.status, "connected");

  const offRequestCount = socket.sent.filter((m) => ["call_tool", "restart_mcp", "add_server", "remove_server"].includes(m.type)).length;
  for (const request of [
    { type: "call_tool", name: "execute_luau", arguments: { code: "print('blocked')" } },
    { type: "restart_mcp" },
    { type: "add_server", server_id: "test" },
    { type: "remove_server", server_id: "test" },
  ]) {
    const response = await sendRuntimeMessage(request);
    assert.equal(response.ok, false, `${request.type} must be rejected while Extension Mode is OFF`);
    assert.equal(response.kind, "extension_mode_off");
  }
  assert.equal(
    socket.sent.filter((m) => ["call_tool", "restart_mcp", "add_server", "remove_server"].includes(m.type)).length,
    offRequestCount,
    "OFF-gated work must never be forwarded to the WebSocket",
  );

  // A dashboard ON update also synchronizes; it permits a fresh request but does
  // not replay any of the earlier rejected calls.
  socket.receive({ type: "extension_mode", extension: extensionSnapshot(true, 5) });
  await flush();
  assert.ok(tabMessages.some((entry) =>
    entry.message.type === "zs-extension-mode" && entry.message.extension.mode.enabled === true
  ), "bridge mode ON must synchronize into the open chat tab");

  const allowedPromise = sendRuntimeMessage({
    type: "call_tool", name: "execute_luau", arguments: { code: "print('fresh')" }, timeout: 1000,
  });
  await flush();
  const forwarded = socket.sent.slice().reverse().find((m) => m.type === "call_tool");
  assert.ok(forwarded, "a new request should be forwarded after the bridge reports mode ON");
  assert.equal(forwarded.arguments.code, "print('fresh')", "re-enabling must not replay cancelled work");
  socket.receive({ type: "tool_result", id: forwarded.id, ok: true, text: "completed", images: [] });
  const allowedResponse = await allowedPromise;
  assert.equal(allowedResponse.ok, true);
  assert.equal(allowedResponse.text, "completed");
  assert.deepEqual(Array.from(allowedResponse.images), []);

  // The content agent's mode handler must stop/invalidate current work on OFF and
  // must not call its bootstrap or agent loop as an automatic resume on ON.
  const modeStart = coreSource.indexOf("  function applyExtensionMode(enabled) {");
  const modeEnd = coreSource.indexOf("\n\n  chrome.runtime.onMessage.addListener", modeStart);
  assert.ok(modeStart >= 0 && modeEnd > modeStart, "content script should handle synchronized Extension Mode");
  const modeHandler = coreSource.slice(modeStart, modeEnd);
  assert.match(modeHandler, /A\.userStopped = true/);
  assert.match(modeHandler, /A\.stop = true/);
  assert.match(modeHandler, /Do not clear userStopped or restart any previously cancelled bootstrap\/run/);
  assert.doesNotMatch(modeHandler, /\b(?:startSession|agentLoop)\s*\(/, "turning mode ON must not resume work");

  console.log("PASS: persisted Extension Mode synchronizes from bridge to chat tabs and gates extension requests.");
  console.log("PASS: turning Extension Mode ON allows only fresh work; cancelled requests are not replayed.");
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
