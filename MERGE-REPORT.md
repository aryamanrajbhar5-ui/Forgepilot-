# ForgePilot 1.8.2 corrected merge report

## Compared sources

- Drive archive: ForgePilot 1.8.0, merged with the local ForgePilot source tree.
- Local source: the user's ForgePilot-personalized 1.6.0 tree.
- Result: ForgePilot 1.8.2 corrected package. The original Drive archive and source tree remain unchanged.

## Merge decisions

| Area | Drive 1.8.0 | Local source | Merged result |
|---|---|---|---|
| Desktop workspace | Liquid Glass dashboard, provider launch, prompts, activity, server management | Local bridge and rebrand fixes | Kept the v1.8 workspace, provider fixes, and operational controls; retained ForgePilot identity |
| AI providers | 12 adapters, including Claude, AI Studio, Grok, and Mistral | Arena composer fixes | Kept all 12 adapters and ported the Arena TipTap/Chat-mode fix without replacing the newer Arena implementation |
| Skills catalog | 13 flat Markdown playbooks | 110 nested guides through progressive disclosure | Skills UI now exposes 123 items: 13 configurable playbooks and 110 Local Guides. Guide content loads on demand; local guides are read-only in the manager, searchable/loadable through the agent, and exportable. |
| Extension controls | No persisted mode/heartbeat control in the Drive bridge/background | Persistent Extension Mode with connection/task tracking | Added backend persistence, heartbeat reporting, dashboard toggle/reconnect, worker-side request gates, and bridge-side enforcement |
| Branding and outbound links | ForgePilot branding and support/demo links | ForgePilot identity | Removed remaining user-facing ZeroScript branding and unrelated promotional/community links; retained provider navigation and local bridge functions |
| Roblox place memory | Existing shared project path | `game.ServerStorage.ZeroScript.Memory` compatibility path | Kept the path unchanged for existing projects |

## Verification

Passed:

- 8 Python regression tests, including full local-guide catalog discovery, lazy content loading, read-only enforcement, and compact prompt summaries.
- 4 browser-extension JavaScript regression suites: mode synchronization, Arena TipTap/legacy textarea behavior, ChatGPT composer behavior, and parser cases.
- JavaScript syntax checks across dashboard and extension files; Python compilation.
- Manifest validation: version 1.8.2 and 12 provider content-script integrations.
- Catalog assertions: 123 total items (13 playbooks + 110 local guides).
- Desktop API smoke checks for status counts and on-demand guide content retrieval (with a WebSocket dependency stub).
- ZIP integrity check (CRC).

Not verified in this sandbox:

- The environment does not have the `websockets` package installed, so the actual desktop bridge was not run normally. The Windows launch scripts install/check this dependency.
- No live Roblox Studio MCP process or real browser provider session was available. End-to-end manual-send behavior and Studio integration still require an installation smoke test on the target machine.
