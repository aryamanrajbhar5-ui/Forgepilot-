# ForgePilot Browser Extension

ForgePilot adds a local Roblox Studio agent bar to supported AI chat providers. It connects to the desktop bridge at `127.0.0.1:17613` and uses the active local MCP servers.

## Install

1. Start the ForgePilot desktop app or `start.bat` from the extracted package.
2. Open Chrome or Edge extensions, enable Developer mode, and choose **Load unpacked**.
3. Select this `forgepilot-extension` folder.
4. Open a supported provider chat and reload the page after installing or updating the extension.

The extension has provider-specific adapters for Claude, DeepSeek, ChatGPT, Gemini, Google AI Studio, Grok, Mistral Le Chat, Kimi, GLM, Qwen, Arena, and Meta AI. Provider navigation remains available in the in-page menu.

Extension Mode is controlled from the ForgePilot desktop app. Turning it off blocks new extension-originated tool calls and cancels queued work; work already in progress is allowed to finish safely.
