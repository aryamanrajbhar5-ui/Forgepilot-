// SPDX-License-Identifier: GPL-3.0-or-later
// Regression test for the Arena composer change (2026-11): Arena replaced the
// legacy <textarea> inside the composer <form> with a TipTap/ProseMirror
// contenteditable (`.editor-content`). The old adapter only looked for
// "form textarea", so getEditor() returned null, the ForgePilot bar never
// anchored, and Start could not be clicked. This test loads the REAL provider
// and verifies it finds the contenteditable editor, reads/writes its text,
// and honors manual-send review without clicking Send.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const src = fs.readFileSync(path.join(__dirname, "providers/arena.js"), "utf8");

// The adapter must know about the new composer shape.
assert.ok(src.includes('".editor-content .tiptap"'), "adapter must find the TipTap editor by structure, not contenteditable value");
assert.ok(src.includes('execCommand("insertText"'), "adapter must write via insertText for ProseMirror");
assert.ok(src.includes('SUPPORTED_MODES = new Set(["direct", "chat"])'), "adapter must accept the renamed Chat mode");

function makeEl(props) {
  return Object.assign({
    tagName: "DIV",
    classList: [],
    dataset: {},
    textContent: "",
    innerText: "",
    offsetParent: {},
    parentElement: null,
    focus() {},
    dispatchEvent() { return true; },
    setAttribute(name, value) { if (name === "contenteditable") this.contentEditable = value; },
    getAttribute() { return null; },
    removeAttribute() {},
    closest() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    getClientRects() { return [{}]; },
    contains() { return false; },
  }, props);
}

function loadProvider({ legacyTextarea }) {
  const form = makeEl({ tagName: "FORM" });
  const editor = legacyTextarea
    ? makeEl({ tagName: "TEXTAREA", value: "legacy draft" })
    : makeEl({ tagName: "DIV", contentEditable: "true", textContent: "", innerText: "" });
  editor.closest = (sel) => (sel === "form" ? form : null);

  let sendClicked = false;
  const sendBtn = makeEl({ tagName: "BUTTON", disabled: false });
  sendBtn.getAttribute = (n) => (n === "aria-label" ? "Send message" : null);
  sendBtn.click = () => { sendClicked = true; };

  const documentStub = {
    querySelectorAll(sel) {
      if (sel === "form textarea") return legacyTextarea ? [editor] : [];
      if (sel.includes("contenteditable") || sel.includes("tiptap")) return legacyTextarea ? [] : [editor];
      if (sel === "button") return [sendBtn];
      return [];
    },
    querySelector() { return null; },
    createRange() { return { selectNodeContents() {} }; },
    execCommand(cmd, _ui, val) {
      if (cmd === "insertText") { editor.textContent = val; editor.innerText = val; return true; }
      return false;
    },
  };
  const windowStub = {
    getSelection() { return { removeAllRanges() {}, addRange() {} }; },
    HTMLTextAreaElement: undefined,
    __zsHoldSend: true,
  };
  const sandbox = {
    document: documentStub,
    window: windowStub,
    location: { pathname: "/text/direct" },
    Event: class { constructor(type) { this.type = type; } },
    KeyboardEvent: class { constructor(type, opts) { this.type = type; Object.assign(this, opts); } },
    setTimeout, clearTimeout, setInterval, clearInterval,
    console,
  };
  sandbox.window.window = sandbox.window;
  const ctx = vm.createContext(sandbox);
  const provider = vm.runInContext(src + "\nZSProvider", ctx);
  return { provider, editor, form, wasSendClicked: () => sendClicked };
}

(async () => {
  // New layout: TipTap contenteditable, no textarea anywhere.
  {
    const { provider, editor, form, wasSendClicked } = loadProvider({ legacyTextarea: false });
    assert.equal(provider.getEditor(), editor, "getEditor must find the contenteditable composer");
    assert.equal(provider.composerFrame(), form, "composerFrame must resolve to the composer form");
    assert.equal(provider.editorText(), "", "empty composer reads as empty");
    const result = await provider.typeAndSend("hello from the test");
    assert.equal(result, "zs-held", "manual-send review must hold the draft");
    assert.equal(editor.textContent, "hello from the test", "draft must be written into the editor");
    assert.equal(provider.editorText(), "hello from the test", "editorText must read the draft back");
    assert.equal(wasSendClicked(), false, "manual-send must never click Send");
    console.log("PASS: Arena TipTap contenteditable composer is found, written, and held for review.");
  }

  // Locked editor (the bootstrap state): setInputLock flips contenteditable
  // to "false" BEFORE ensureComposerReady runs. The editor must stay findable
  // and writable - this was the "Arena mode not ready" failure.
  {
    const { provider, editor, wasSendClicked } = loadProvider({ legacyTextarea: false });
    provider.setInputLock(true);
    assert.equal(editor.contentEditable, "false", "lock must set contenteditable=false");
    assert.equal(provider.getEditor(), editor, "locked editor must still be found");
    assert.ok(provider.composerFrame(), "composerFrame must resolve while locked");
    const result = await provider.typeAndSend("draft while locked");
    assert.equal(result, "zs-held", "held draft must return zs-held even while locked");
    assert.equal(editor.textContent, "draft while locked", "injection must work while locked");
    assert.equal(editor.contentEditable, "true", "held draft must leave the editor editable for the user");
    assert.equal(wasSendClicked(), false, "manual-send must never click Send");
    provider.setInputLock(false);
    assert.equal(editor.contentEditable, "true", "unlock must restore contenteditable=true");
    console.log("PASS: Arena editor stays findable and writable while locked.");
  }

  // Legacy layout: textarea inside the form still wins.
  {
    const { provider, editor } = loadProvider({ legacyTextarea: true });
    assert.equal(provider.getEditor(), editor, "legacy textarea must still be found");
    assert.equal(provider.editorText(), "legacy draft", "legacy textarea value must be read");
    console.log("PASS: Arena legacy textarea composer still works.");
  }
})().catch((e) => { console.error(e); process.exit(1); });
