#!/usr/bin/env python3
"""Validate n8n workflow JSON and the catalog's Markdown.

Standard library only, so it runs in CI with no install step.

Workflow checks (every *.json that looks like an n8n workflow):
  - the file parses as JSON
  - it has a non-empty "nodes" list and a "connections" object
  - node names are unique
  - every connection source and target names a node that exists
  - no credential blocks with real IDs, no hard-coded secrets, tokens,
    keyed webhook URLs or personal email addresses

Markdown checks (every *.md):
  - no em dashes or en dashes
  - every relative link and image points at a file that exists

Usage:
  python scripts/validate_workflows.py                 # this repo
  python scripts/validate_workflows.py ../some-repo    # any folder(s)

Exit code is 1 if any error is found, 0 otherwise. Warnings never fail.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}

# Patterns that should never ship in a public template.
SECRET_PATTERNS = [
    ("Anthropic API key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI / OpenRouter API key", re.compile(r"\bsk-(?:or-|proj-)?[A-Za-z0-9_\-]{32,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("Slack webhook URL", re.compile(r"hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]+")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Firecrawl API key", re.compile(r"\bfc-[a-f0-9]{32}\b")),
    ("Bearer token", re.compile(r"Bearer\s+[A-Za-z0-9_\-\.=]{30,}")),
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Key in query string", re.compile(r"[?&](?:api_?key|token|access_token|key)=[A-Za-z0-9_\-]{20,}", re.I)),
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
# Addresses that are obviously placeholders or documentation examples.
EMAIL_ALLOW = re.compile(
    r"(@example\.(com|org|net)|@acme\.|@yourcompany\.|@your-?domain\.|@company\.com|@test\.|"
    r"noreply@|no-reply@|you@|user@|name@|someone@|jane@|john@|YOUR_|@placeholder)",
    re.I,
)

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
DASHES = {"\u2014": "em dash", "\u2013": "en dash"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.workflows = 0
        self.markdown = 0

    def error(self, where: Path, msg: str) -> None:
        self.errors.append(f"ERROR   {where}: {msg}")

    def warn(self, where: Path, msg: str) -> None:
        self.warnings.append(f"WARN    {where}: {msg}")


def iter_files(root: Path, suffix: str):
    for path in sorted(root.rglob(f"*{suffix}")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        yield path


def looks_like_workflow(data: object) -> bool:
    return isinstance(data, dict) and ("nodes" in data or "connections" in data)


def scan_strings(value: object):
    """Yield every string inside a JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from scan_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from scan_strings(v)


def check_workflow(path: Path, rep: Report) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        rep.error(path, f"invalid JSON ({exc})")
        return
    except UnicodeDecodeError:
        rep.error(path, "file is not UTF-8")
        return

    if not looks_like_workflow(data):
        return  # some other JSON file, e.g. package.json
    rep.workflows += 1

    nodes = data.get("nodes")
    conns = data.get("connections")
    if not isinstance(nodes, list) or not nodes:
        rep.error(path, "missing or empty 'nodes' list")
        return
    if not isinstance(conns, dict):
        rep.error(path, "missing 'connections' object")
        return

    names: set[str] = set()
    for i, node in enumerate(nodes):
        if not isinstance(node, dict):
            rep.error(path, f"node #{i} is not an object")
            continue
        name = node.get("name")
        for key in ("name", "type", "typeVersion", "parameters"):
            if key not in node:
                rep.error(path, f"node #{i} ({name or '?'}) has no '{key}'")
        if name in names:
            rep.error(path, f"duplicate node name '{name}'")
        if name:
            names.add(name)

        creds = node.get("credentials")
        if isinstance(creds, dict):
            for ctype, cval in creds.items():
                if isinstance(cval, dict) and cval.get("id"):
                    rep.warn(path, f"node '{name}' ships a credential ID for {ctype} "
                                   "(harmless without the instance, but templates should strip it)")

    for source, outputs in conns.items():
        if source not in names:
            rep.error(path, f"connection from unknown node '{source}'")
        if not isinstance(outputs, dict):
            continue
        for _ctype, branches in outputs.items():
            for branch in branches or []:
                for link in branch or []:
                    target = link.get("node") if isinstance(link, dict) else None
                    if target and target not in names:
                        rep.error(path, f"'{source}' connects to unknown node '{target}'")

    for text in scan_strings(data):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                rep.error(path, f"possible {label}: {pattern.search(text).group(0)[:24]}...")
        for email in EMAIL_RE.findall(text):
            if not EMAIL_ALLOW.search(email) and not email.lower().endswith((".png", ".jpg", ".svg")):
                rep.warn(path, f"email address in workflow: {email} (placeholder or real?)")


def check_markdown(path: Path, rep: Report) -> None:
    rep.markdown += 1
    text = path.read_text(encoding="utf-8")
    in_code = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        for ch, label in DASHES.items():
            if ch in line:
                rep.error(path, f"line {lineno}: {label} found")
        if in_code:
            continue
        for target in LINK_RE.findall(re.sub(r"`[^`]*`", "", line)):
            if re.match(r"^[a-z][a-z0-9+.\-]*:", target, re.I) or target.startswith("#"):
                continue  # external URL, mailto, or in-page anchor
            if "<" in target:
                continue  # template placeholder such as assets/<name>.png
            rel = target.split("#", 1)[0]
            if rel and not (path.parent / rel).exists():
                rep.error(path, f"line {lineno}: broken relative link '{target}'")


def main(argv: list[str]) -> int:
    roots = [Path(a) for a in argv] or [Path(__file__).resolve().parent.parent]
    rep = Report()
    for root in roots:
        if not root.is_dir():
            print(f"not a directory: {root}", file=sys.stderr)
            return 2
        for path in iter_files(root, ".json"):
            check_workflow(path, rep)
        for path in iter_files(root, ".md"):
            check_markdown(path, rep)

    for line in rep.warnings + rep.errors:
        print(line)
    print(f"\nChecked {rep.workflows} workflow file(s) and {rep.markdown} Markdown file(s): "
          f"{len(rep.errors)} error(s), {len(rep.warnings)} warning(s).")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
