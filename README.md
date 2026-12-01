# ForgePilot — Roblox Studio AI Workspace

ForgePilot is a local desktop bridge and browser extension that lets supported AI chat providers work with your Roblox Studio project through MCP tools. The app runs locally; your prompts and project files are not routed through a ForgePilot-hosted service.

## Included

- Liquid Glass desktop workspace based on the latest ForgePilot interface.
- Browser extension support for Claude, DeepSeek, ChatGPT, Gemini, Google AI Studio, Grok, Mistral Le Chat, Kimi, GLM, Qwen, Arena, and Meta AI.
- Roblox Studio MCP bridge with provider status, health checks, tool activity, server management, and Extension Mode controls.
- Thirteen v1.8 playbooks and 70 local development guides in this release candidate.
- Extension Mode can block new browser-originated work; queued work is cancelled and already-running operations drain safely.

## Windows setup

1. Extract the complete package to a writable folder.
2. Run `ForgePilot.vbs` for the desktop app, or `start.bat` for the console bridge.
3. In Chrome or Edge, open the browser's extensions page, enable Developer mode, and load the `forgepilot-extension` folder as an unpacked extension.
4. Open Roblox Studio, enable its MCP server in Assistant Settings, and open a place.
5. Open a supported AI chat and start a new ForgePilot session.

## macOS

Run `MacOS_Start.command`, then load the unpacked `forgepilot-extension` folder in a Chromium-based browser. Roblox Studio MCP connectivity depends on the installed Studio/MCP environment.

## Local configuration and data

- The desktop app and bridge run on the local machine.
- Built-in playbooks and local skill guides are stored under `skills/`.
- Extension Mode state is stored in `data/extension_control.json`.
- The established in-place project memory location remains `game.ServerStorage.ZeroScript.Memory` for backward compatibility.

## Development checks

Python modules can be checked with `python -m compileall .`. Extension JavaScript syntax can be checked with `node --check` on the extension scripts. The regression suite is in `tests/` and `forgepilot-extension/`.

## License

ForgePilot is a modified build based on [ZeroScript Free](https://github.com/sebattfg/ZeroScript-Free), maintained upstream by sebattfg and its contributors. See `LICENSE` for the GNU GPL and the source headers for SPDX notices. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for bundled guide licenses, exclusions, and provenance still under review.

See [CHANGELOG.md](CHANGELOG.md), [MERGE-REPORT.md](MERGE-REPORT.md), and [AUDIT-2026-12-01.md](AUDIT-2026-12-01.md) for recorded modifications to the inherited code.
