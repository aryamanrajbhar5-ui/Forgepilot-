# Build information

This document records the original 1.8.2 merge before the release candidate exclusions. The candidate includes 13 playbooks and 70 local guides.

- Product build: ForgePilot 1.8.2 corrected merge
- Skills catalog: 123 available entries (13 configurable playbooks + 110 read-only local guides)
- Desktop interface/provider/playbook baseline: ForgePilot 1.8.0 from the user's connected Drive archive
- Local compatibility baseline: ForgePilot-personalized ForgePilot 1.6.0 source
- Browser extension manifest: 1.8.2
- Supported provider adapters: 12
- Bundled playbooks: 13 built-in Markdown guides plus 110 nested local guides
- Roblox in-place project memory path: `game.ServerStorage.ZeroScript.Memory` (intentionally unchanged)

Verification run in this workspace:

- 8 Python regression tests passed, including all 110 local-guide catalog and read-only checks.
- Desktop API smoke checks passed for catalog counts and on-demand guide content retrieval.
- 4 browser-extension JavaScript suites passed (Extension Mode, Arena composer, ChatGPT composer, parser).
- JavaScript syntax checks passed across the dashboard and extension scripts.
- Python compilation, manifest validation, and desktop status payload smoke test passed.

The live Roblox Studio/MCP process and a real browser session were not available in this sandbox, so those runtime integrations still require a local smoke test after installation.
