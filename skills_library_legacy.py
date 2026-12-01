# # SPDX-License-Identifier: GPL-3.0-or-later
# skills.py
# ──────────────────────────────────────────────────────────────────────────
#  ForgePilot Skill Library (bridge-side)
#
#  Serves a folder of expert "skills" (curated Roblox knowledge guides) to the
#  AI as three local commands, answered by the bridge itself - no MCP server,
#  no Studio connection needed:
#
#    list_skills                      -> catalog: name, description, files
#    load_skill {name, file?}         -> a skill's SKILL.md, or one deeper file
#    search_skills {query}            -> grep across every skill file
#
#  A skill is a folder under <package>/skills/ containing a SKILL.md with YAML
#  frontmatter (at least `name` and `description`), plus optional subfolders of
#  deeper reference files (references/, workflows/, templates/, ...). This is
#  the same progressive-disclosure layout Roqer's bundled roblox-* skills and
#  the roblox-game skill use: a compact guide up front, deep detail on demand.
#
#  Design notes:
#   - stdlib only (the bridge deliberately has no deps besides websockets).
#   - Frontmatter parsing is a tolerant mini-parser for the two keys we need
#     (name, description) - no full YAML dependency.
#   - load_skill's "file" param is path-traversal guarded: the resolved path
#     must stay inside the skill folder.
#   - Every read is size-capped so one skill can never blow up the chat.
#   - The catalog rescans on demand (it is small), so dropping a new skill
#     folder in is picked up without restarting the bridge.
# ──────────────────────────────────────────────────────────────────────────

import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS_DIR = os.path.join(HERE, "skills")

# Caps chosen for consumer-chat context budgets: a loaded guide is a chat
# message, not a file transfer.
MAX_LOAD_CHARS = 60_000      # a single load_skill response
MAX_INDEX_DESC = 160         # description length kept in the catalog listing
MAX_SEARCH_HITS = 12         # matches returned by search_skills
MAX_SEARCH_CHARS = 4_000     # total response size for search_skills

TOOL_SPECS = [
    {
        "name": "list_skills",
        "description":
            "List the ForgePilot skill library - expert Roblox guides (Luau, architecture, "
            "security, data, GUI, genres, workflows) with each skill's description and file list. "
            "Run this (or read the skill index in the system prompt) before building anything substantial, "
            "then load_skill the ones that match the task.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
        "server": "skills",
    },
    {
        "name": "load_skill",
        "description":
            "Load a skill from the ForgePilot skill library. With just \"name\" it returns the skill's "
            "main guide (SKILL.md). Add \"file\" (a path from the skill's file list, e.g. "
            "\"references/full.md\", \"workflows/new-game.md\", \"templates/genre-tycoon.md\") to load one "
            "deeper reference/workflow/template instead. Load only what the task needs - each load is a turn.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Skill name exactly as listed by list_skills (e.g. \"roblox-security\")."},
                "file": {"type": "string", "description": "Optional deeper file inside the skill (e.g. \"references/full.md\"). Omitted = the skill's main SKILL.md."},
            },
            "required": ["name"],
        },
        "server": "skills",
    },
    {
        "name": "search_skills",
        "description":
            "Search every file in the ForgePilot skill library for a keyword or phrase (case-insensitive). "
            "Returns matching skill files with short snippets - use when you are unsure which skill covers "
            "a topic, then load_skill the right one.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword or phrase to find, e.g. \"ProfileService\" or \"RemoteEvent rate limit\"."},
            },
            "required": ["query"],
        },
        "server": "skills",
    },
]

_LOCAL_TOOL_NAMES = {t["name"] for t in TOOL_SPECS}


def is_local_tool(name):
    """True when this command is served by the skill library, not an MCP server."""
    return (name or "").split("/")[-1].split(".")[0] in _LOCAL_TOOL_NAMES


# ── Frontmatter mini-parser ─────────────────────────────────────────────────
# Handles the shapes actually present in the bundled skills:
#   name: roblox-luau-core
#   description: "single line, quoted"
#   description: >            (folded block - following indented lines)
#   description: plain text
def _parse_frontmatter(text):
    meta = {}
    if not text.startswith("---"):
        return meta, text
    end = text.find("\n---", 3)
    if end < 0:
        return meta, text
    block = text[3:end]
    body = text[end + 4:]
    lines = block.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1).lower(), m.group(2).strip()
        if val in (">", "|", ">-", "|-"):
            # folded/literal block: consume following indented lines
            chunk = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                chunk.append(lines[i].strip())
                i += 1
            val = " ".join(x for x in chunk if x)
        else:
            i += 1
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        meta[key] = val
    return meta, body


def _read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


class SkillLibrary:
    """Scans skills/ and answers the three local commands."""

    def __init__(self, root=SKILLS_DIR):
        self.root = root

    # ── scanning ────────────────────────────────────────────────────────────
    def _skill_dirs(self):
        try:
            names = sorted(os.listdir(self.root))
        except OSError:
            return []
        out = []
        for n in names:
            d = os.path.join(self.root, n)
            if os.path.isdir(d) and os.path.isfile(os.path.join(d, "SKILL.md")):
                out.append((n, d))
        return out

    def _files_of(self, skill_dir):
        """Relative paths of every .md file in the skill, SKILL.md first."""
        files = []
        for base, _dirs, names in os.walk(skill_dir):
            for n in sorted(names):
                if n.lower().endswith(".md"):
                    rel = os.path.relpath(os.path.join(base, n), skill_dir)
                    files.append(rel.replace(os.sep, "/"))
        files.sort(key=lambda r: (r != "SKILL.md", r))
        return files

    def catalog(self):
        """[{name, description, files, source_dir}] sorted by name."""
        out = []
        for name, d in self._skill_dirs():
            text = _read(os.path.join(d, "SKILL.md")) or ""
            meta, _body = _parse_frontmatter(text)
            desc = (meta.get("description") or "").strip()
            if len(desc) > MAX_INDEX_DESC:
                desc = desc[:MAX_INDEX_DESC - 1].rstrip() + "…"
            out.append({
                "name": meta.get("name") or name,
                "description": desc,
                "files": self._files_of(d),
                "source_dir": d,
            })
        return out

    # ── command handlers ────────────────────────────────────────────────────
    def call(self, name, args):
        """Dispatch one local tool call. Always returns a plain string result
        (the bridge's safe_call wraps it into {ok, text} like an MCP tool)."""
        try:
            if name == "list_skills":
                return self._list_skills()
            if name == "load_skill":
                return self._load_skill(args.get("name") or "", args.get("file") or "")
            if name == "search_skills":
                return self._search_skills(args.get("query") or "")
            return f"ERROR: unknown skill command '{name}'. Valid: list_skills, load_skill, search_skills."
        except Exception as e:  # never let a book bug kill the agent loop
            return f"ERROR: skill library failure ({type(e).__name__}: {e}). Try again or continue without the skill."

    def _list_skills(self):
        cat = self.catalog()
        if not cat:
            return ("The skill library is empty - no folder under 'skills/' contains a SKILL.md. "
                    "Continue without skills (you are not at fault; tell the user the library is missing).")
        lines = [f"ForgePilot skill library - {len(cat)} skills. Load one with "
                 f'{{"command": "load_skill", "params": {{"name": "..."}}}} (add "file" for a deeper file):', ""]
        for s in cat:
            lines.append(f"* {s['name']} - {s['description'] or '(no description)'}")
            if s["files"]:
                deeper = [f for f in s["files"] if f != "SKILL.md"]
                if deeper:
                    shown = ", ".join(deeper[:8])
                    more = f" (+{len(deeper) - 8} more)" if len(deeper) > 8 else ""
                    lines.append(f"    files: {shown}{more}")
        return "\n".join(lines)

    def _find_skill(self, name):
        want = (name or "").strip().lower()
        if not want:
            return None
        for n, d in self._skill_dirs():
            if n.lower() == want:
                return d
        # tolerate frontmatter name differing from folder name
        for n, d in self._skill_dirs():
            meta, _ = _parse_frontmatter(_read(os.path.join(d, "SKILL.md")) or "")
            if (meta.get("name") or "").lower() == want:
                return d
        return None

    def _load_skill(self, name, file_rel):
        d = self._find_skill(name)
        if d is None:
            cat = ", ".join(s["name"] for s in self.catalog())
            return (f"ERROR: no skill named '{name}'. Available skills: {cat}. "
                    "Use an exact name from list_skills.")
        target = os.path.join(d, "SKILL.md")
        label = f"{name}/SKILL.md"
        if file_rel:
            # Path-traversal guard: the resolved path must stay inside the skill.
            rel = file_rel.strip().replace("\\", "/")
            cand = os.path.realpath(os.path.join(d, rel))
            root = os.path.realpath(d)
            if not (cand == root or cand.startswith(root + os.sep)):
                return (f"ERROR: invalid file '{file_rel}' - it escapes the skill folder. "
                        "Use a path from the skill's file list (e.g. \"references/full.md\").")
            if not os.path.isfile(cand):
                avail = ", ".join(self._files_of(d))
                return (f"ERROR: skill '{name}' has no file '{rel}'. Available files: {avail or 'none'}.")
            target, label = cand, f"{name}/{rel}"
        text = _read(target)
        if text is None:
            return f"ERROR: could not read {label}."
        note = ""
        if len(text) > MAX_LOAD_CHARS:
            text = text[:MAX_LOAD_CHARS]
            note = ("\n\n(... TRUNCATED at the size cap. For the rest, load this skill's deeper files "
                    "individually via load_skill with the \"file\" param, in reading order.)")
        head = f"=== skill file: {label} ===\n"
        return head + text.strip() + note

    def _search_skills(self, query):
        q = query.strip().lower()
        if len(q) < 2:
            return "ERROR: search_skills needs a query of at least 2 characters."
        hits = []
        total = 0
        for n, d in self._skill_dirs():
            for rel in self._files_of(d):
                text = _read(os.path.join(d, rel))
                if not text:
                    continue
                for ln, line in enumerate(text.split("\n"), 1):
                    if q in line.lower():
                        snippet = line.strip()
                        if len(snippet) > 160:
                            # centre the snippet on the match
                            at = line.lower().find(q)
                            start = max(0, at - 60)
                            snippet = ("…" if start else "") + line[start:start + 160].strip() + "…"
                        hits.append(f"* {n}/{rel}:{ln}: {snippet}")
                        total += 1
                        if total >= MAX_SEARCH_HITS:
                            break
                if total >= MAX_SEARCH_HITS:
                    break
            if total >= MAX_SEARCH_HITS:
                break
        if not hits:
            return (f"No skill file mentions '{query}'. Try a shorter keyword, or list_skills to browse. "
                    "The library covers Roblox/Luau topics only.")
        out = [f"Skill library matches for '{query}' ({len(hits)} shown, best effort):", ""] + hits
        out.append("")
        out.append('Load a full file with {"command": "load_skill", "params": {"name": "...", "file": "..."}}.')
        res = "\n".join(out)
        return res[:MAX_SEARCH_CHARS] + ("\n(... truncated)" if len(res) > MAX_SEARCH_CHARS else "")

    # ── v1.7.0 BM25 + Domain Auto-Skill Matcher Across All 110 Skills ───────
    def _ensure_bm25_index(self):
        if getattr(self, "_bm25_docs", None) is not None:
            return
        import math
        docs = []
        df = {}
        for name, d in self._skill_dirs():
            raw = _read(os.path.join(d, "SKILL.md")) or ""
            meta, body = _parse_frontmatter(raw)
            title_desc = f"{name.replace('-', ' ')} {meta.get('description', '')}"
            # Weight skill name + description 3x so topic precision is razor-sharp
            full_txt = (title_desc + " ") * 3 + body[:4000]
            tokens = [t for t in re.findall(r"[a-z0-9]{3,}", full_txt.lower())]
            tf = {}
            for tok in tokens:
                tf[tok] = tf.get(tok, 0) + 1
            for tok in tf:
                df[tok] = df.get(tok, 0) + 1
            docs.append({"name": name, "tf": tf, "dl": max(1, len(tokens))})
        n_docs = max(1, len(docs))
        avg_dl = sum(x["dl"] for x in docs) / n_docs
        idf = {
            tok: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
            for tok, freq in df.items()
        }
        self._bm25_docs = docs
        self._bm25_idf = idf
        self._bm25_avgdl = avg_dl

    def auto_match(self, prompt_text, pinned_names=None, max_auto=2, max_chars_each=2_600):
        """Return [{name, reason, content}] combining explicitly pinned skills
        and top BM25-scored skills across ALL 110 bundled skills (0 turns used)."""
        pinned_names = [str(x).strip() for x in (pinned_names or []) if str(x).strip()]
        chosen = []
        seen = set()

        for pname in pinned_names[:3]:
            d = self._find_skill(pname)
            if d and pname.lower() not in seen:
                seen.add(pname.lower())
                chosen.append((pname, "pinned"))

        stop_words = {"generate", "create", "build", "make", "model", "from", "with", "into", "this", "that", "the", "for", "and", "game"}
        self._ensure_bm25_index()
        q_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", (prompt_text or "").lower()) if t not in stop_words}
        scored = []
        k1, b = 1.5, 0.75
        for doc in self._bm25_docs:
            if doc["name"].lower() in seen:
                continue
            score = 0.0
            tf_map = doc["tf"]
            dl = doc["dl"]
            for qt in q_tokens:
                f = tf_map.get(qt, 0)
                if f > 0:
                    idf_val = self._bm25_idf.get(qt, 0.0)
                    score += idf_val * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / self._bm25_avgdl))
            if score >= 3.5:
                scored.append((score, doc["name"]))

        scored.sort(key=lambda x: x[0], reverse=True)
        for _sc, sname in scored[:max_auto]:
            seen.add(sname.lower())
            chosen.append((sname, "bm25-matched"))

        results = []
        for sname, reason in chosen:
            raw = self._load_skill(sname, "")
            if raw.startswith("ERROR:"):
                continue
            if len(raw) > max_chars_each:
                raw = raw[:max_chars_each] + "\n\n(... auto-skill preview capped; call load_skill for deeper files)"
            results.append({
                "name": sname,
                "reason": reason,
                "content": raw,
            })
        return results


# One shared instance - the bridge imports and uses this.
LIBRARY = SkillLibrary()
