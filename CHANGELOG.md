# ForgePilot changelog

## 1.8.2 — catalog and branding correction

- Exposed all 110 nested local guides in the Skills catalog under Local Guides, with on-demand detail loading, read-only controls, export, and independent catalog counts.
- Kept the 13 configurable playbooks distinct from the 110 guides; local guides are not falsely counted as enabled playbooks or injected into every prompt.
- Removed remaining user-facing ZeroScript branding while preserving the compatibility path `game.ServerStorage.ZeroScript.Memory`.
- Added regression coverage for catalog completeness, lazy loading, read-only behavior, and compact prompt summaries.

### Previous merged build

## 1.8.1 — merged build

### Integrated
- Retained the v1.8 Liquid Glass desktop workspace, twelve provider adapters, thirteen built-in playbooks, prompt studio, activity inspector, and MCP server management.
- Added durable Extension Mode control to the desktop Connections view and enforced it in the browser worker and bridge. Turning the mode off blocks new extension calls, cancels queued work, and lets an already-running operation drain safely.
- Preserved the local 110-guide progressive-disclosure library (`list_skills`, `load_skill`, and `search_skills`) alongside the v1.8 playbooks.
- Merged the Arena TipTap composer fix for the renamed Chat mode while retaining the v1.8 Arena response and image-handling improvements.
- Rebranded the desktop app and extension to ForgePilot while retaining the established in-place memory address `game.ServerStorage.ZeroScript.Memory`.
- Removed unrelated promotional/support links; supported provider navigation, local bridge URLs, and operational controls remain.

### Verification
- Python regression tests cover mode persistence, fail-closed settings, task cancellation/draining, bridge-side enforcement, and discovery of the 110 local guides.
- JavaScript regression tests cover Arena TipTap/legacy composers, synchronized Extension Mode, ChatGPT composer behavior, and command parsing.

## 1.8.0 — upstream desktop release

- Added a Liquid Glass desktop workspace, thirteen built-in playbooks, provider updates, and twelve supported AI providers.
