"""Agent progress monitor: a local read-only dashboard for Claude Code agents and sub-agents.

Run from the repo root:
    python tools/agent-monitor/server.py            # then open http://127.0.0.1:8765

It reads (never writes) Claude Code's transcripts under ~/.claude/projects/<this project>/
plus this repo's git status, docs/approvals.md and docs/qa/bugs/. Binds to loopback only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
CLAUDE_HOME = Path.home() / ".claude"
ACTIVE_SECS = 180  # transcript touched within this window -> "running"
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", "dist", ".ruff_cache", ".mypy_cache"}
SKIP_DIRS |= {".pytest_cache", "test-results", "playwright-report", "tools"}

GIT = shutil.which("git") or "git"

_cache: dict[str, tuple[float, int, dict[str, Any]]] = {}


def project_dir() -> Path:
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(REPO))
    return CLAUDE_HOME / "projects" / slug


def ts(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def short(text: Any, n: int = 140) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def describe_tool(name: str, inp: dict[str, Any]) -> str:
    for key in ("description", "file_path", "path", "pattern", "url", "query", "command", "prompt"):
        if inp.get(key):
            val = str(inp[key])
            if key == "file_path":
                val = val.replace(str(REPO) + "\\", "").replace(str(REPO) + "/", "")
            return short(val, 120)
    return ""


def parse_transcript(path: Path) -> dict[str, Any]:
    st = path.stat()
    key = str(path)
    hit = _cache.get(key)
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        return hit[2]
    first = last = None
    tools = 0
    tool_counts: dict[str, int] = {}
    actions: list[dict[str, Any]] = []
    last_text = ""
    prompt = ""
    tokens_out = 0
    model = ""
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            kind = d.get("type")
            if kind not in ("assistant", "user"):
                continue
            t = ts(d.get("timestamp"))
            if t:
                first = first or t
                last = t
            msg = d.get("message") or {}
            content = msg.get("content")
            if kind == "user":
                if not prompt and isinstance(content, str):
                    prompt = content
                elif not prompt and isinstance(content, list):
                    texts = [c.get("text", "") for c in content if c.get("type") == "text"]
                    prompt = " ".join(texts)
                continue
            model = msg.get("model") or model
            tokens_out += (msg.get("usage") or {}).get("output_tokens", 0) or 0
            for c in content if isinstance(content, list) else []:
                if c.get("type") == "tool_use":
                    tools += 1
                    name = c.get("name", "?")
                    tool_counts[name] = tool_counts.get(name, 0) + 1
                    actions.append(
                        {"t": t, "tool": name, "detail": describe_tool(name, c.get("input") or {})}
                    )
                elif c.get("type") == "text" and c.get("text", "").strip():
                    last_text = c["text"]
                    actions.append({"t": t, "tool": "says", "detail": short(c["text"], 160)})
    result = {
        "first": first,
        "last": last,
        "tools": tools,
        "tool_counts": dict(sorted(tool_counts.items(), key=lambda kv: -kv[1])[:6]),
        "actions": actions[-12:][::-1],
        "last_text": short(last_text, 600),
        "prompt": short(prompt, 400),
        "tokens_out": tokens_out,
        "model": model,
        "mtime": st.st_mtime,
        "size": st.st_size,
    }
    _cache[key] = (st.st_mtime, st.st_size, result)
    return result


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def collect_sessions(now: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pdir = project_dir()
    sessions: list[dict[str, Any]] = []
    agents: list[dict[str, Any]] = []
    if not pdir.exists():
        return sessions, agents
    for jl in sorted(pdir.glob("*.jsonl")):
        sid = jl.stem
        sdir = pdir / sid
        title = read_json(sdir / "custom-title.json").get("customTitle") or sid[:8]
        info = parse_transcript(jl)
        sub_dir = sdir / "subagents"
        sub_metas = sorted(sub_dir.glob("*.meta.json")) if sub_dir.exists() else []
        sessions.append(
            {
                "id": sid,
                "title": title,
                "last": info["last"] or info["mtime"],
                "first": info["first"],
                "active": now - info["mtime"] < ACTIVE_SECS,
                "tools": info["tools"],
                "subagents": len(sub_metas),
                "actions": info["actions"][:5],
            }
        )
        for meta_path in sub_metas:
            meta = read_json(meta_path)
            tpath = meta_path.with_name(meta_path.name.replace(".meta.json", ".jsonl"))
            tinfo = parse_transcript(tpath) if tpath.exists() else {}
            mtime = tinfo.get("mtime") or meta_path.stat().st_mtime
            if meta.get("finished"):
                status = "done"
            elif meta.get("stoppedByUser"):
                status = "stopped"
            elif now - mtime < ACTIVE_SECS:
                status = "running"
            else:
                status = "idle"
            agents.append(
                {
                    "id": meta_path.name.split(".")[0],
                    "session": title,
                    "type": meta.get("agentType", "?"),
                    "description": meta.get("description", ""),
                    "model": tinfo.get("model") or meta.get("model", ""),
                    "status": status,
                    "first": tinfo.get("first"),
                    "last": tinfo.get("last") or mtime,
                    "tools": tinfo.get("tools", 0),
                    "tool_counts": tinfo.get("tool_counts", {}),
                    "tokens_out": tinfo.get("tokens_out", 0),
                    "actions": tinfo.get("actions", []),
                    "last_text": tinfo.get("last_text", ""),
                    "prompt": tinfo.get("prompt", ""),
                }
            )
    sessions.sort(key=lambda s: -(s["last"] or 0))
    agents.sort(key=lambda a: -(a["first"] or a["last"] or 0))
    return sessions, agents


def git(*args: str) -> str:
    try:
        out = subprocess.run(  # noqa: S603 (fixed git argv, no user input)
            [GIT, *args], cwd=REPO, capture_output=True, text=True, timeout=10, check=False
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def collect_repo() -> dict[str, Any]:
    status = git("status", "--porcelain").splitlines()
    commits = git("log", "--oneline", "-8").splitlines()
    gates = []
    approvals = REPO / "docs" / "approvals.md"
    if approvals.exists():
        for line in approvals.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\|\s*(Gate \d)\s*\|([^|]*)\|([^|]*)\|([^|]*)\|", line)
            if m:
                gates.append(
                    {
                        "gate": m.group(1),
                        "meaning": m.group(2).strip(),
                        "status": m.group(3).strip().strip("*"),
                        "date": m.group(4).strip(),
                    }
                )
    bugs: dict[str, int] = {}
    bug_list = []
    bug_dir = REPO / "docs" / "qa" / "bugs"
    for f in sorted(bug_dir.glob("BUG-*.md")) if bug_dir.exists() else []:
        if "TEMPLATE" in f.name:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        sev = re.search(r"Severity:\s*(\w+)", text)
        stat = re.search(r"Status:\s*(\w+)", text)
        s = sev.group(1) if sev else "?"
        st = stat.group(1) if stat else "?"
        if st.lower() not in ("closed", "fixed", "verified"):
            bugs[s] = bugs.get(s, 0) + 1
        bug_list.append(
            {
                "file": f.name,
                "title": short(text.splitlines()[0].lstrip("# "), 90),
                "severity": s,
                "status": st,
            }
        )
    recent: list[tuple[float, str]] = []
    for root, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            p = Path(root) / name
            with contextlib.suppress(OSError):
                recent.append((p.stat().st_mtime, p.relative_to(REPO).as_posix()))
    recent.sort(reverse=True)
    return {
        "branch": git("branch", "--show-current") or "?",
        "changed": len(status),
        "commits": commits,
        "gates": gates,
        "open_bugs": bugs,
        "bugs": bug_list[-10:],
        "recent_files": [{"t": t, "path": p} for t, p in recent[:15]],
    }


def state() -> dict[str, Any]:
    now = time.time()
    sessions, agents = collect_sessions(now)
    return {
        "now": now,
        "repo_name": REPO.name,
        "sessions": sessions,
        "agents": agents,
        "repo": collect_repo(),
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path.startswith("/api/state"):
            body = json.dumps(state()).encode()
            ctype = "application/json"
        elif self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            ctype = "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: Any) -> None:
        return


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    sys.stdout.write(
        f"Agent monitor: http://127.0.0.1:{args.port}  (started {datetime.now(UTC):%H:%M:%SZ})"
        + "\n"
    )
    srv.serve_forever()


if __name__ == "__main__":
    main()
