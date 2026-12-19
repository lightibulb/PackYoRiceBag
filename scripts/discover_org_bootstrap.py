"""READ-ONLY discovery of the real organization-admin bootstrap path (F04).

The retention capability mdm:imports.retention.manage is registered and enforced,
but the end-to-end BOOTSTRAP GRANT has never been demonstrated. Writing a test
against a guessed API would be fabrication. This prints the actual entry points so
an exact test can be authored against them.

Usage: python scripts/discover_org_bootstrap.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "src" / "pyrb"
NEEDLES = ("bootstrap", "org_admin", "provision", "admin_role")


def main() -> int:
    if not SRC.is_dir():
        sys.stderr.write(f"ABORT: {SRC} not found\n")
        return 1
    hits = 0
    for path in sorted(SRC.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if not any(n in text for n in NEEDLES):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            body = ast.get_source_segment(text, node) or ""
            if not any(n in node.name or n in body for n in NEEDLES):
                continue
            args = [a.arg for a in node.args.args]
            kwonly = [a.arg for a in node.args.kwonlyargs]
            if kwonly:
                args.append("*, " + ", ".join(kwonly))
            rel = path.relative_to(ROOT)
            sys.stdout.write(f"\n{rel}:{node.lineno}\n  def {node.name}({', '.join(args)})\n")
            doc = ast.get_docstring(node)
            if doc:
                sys.stdout.write(f"  \"\"\"{doc.splitlines()[0]}\"\"\"\n")
            hits += 1
    sys.stdout.write(f"\n{hits} candidate function(s). Paste this output to author F04.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
