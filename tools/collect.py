#!/usr/bin/env python3
"""Aggregate each wyred member's own ``docs/`` into the site tree.

WyredPlanDocs step 1.1's collector. Pure standard library — no third-party
imports, and no runtime dependency on the ``gwz`` binary. Run it before
``mkdocs build``::

    python3 tools/collect.py && .venv/bin/mkdocs build

It copies every listed member's ``docs/`` markdown into
``site-src/members/<member>/`` and injects a provenance header into each
collected page so readers edit the SOURCE, not the aggregate. The collector is
READ-ONLY with respect to member repositories: it only ever writes under
``site-src/members/``. Docs are never normative (see CLAUDE.md).
"""
from __future__ import annotations

import shutil
from pathlib import Path

# --- workspace-relative discovery -------------------------------------------
# WyredPlanDocs 1.1 sanctions either ``gwz ls --local`` or a static member
# list. We use a static, curated list so the collector has NO runtime
# dependency (not even the gwz binary) and cannot accidentally aggregate the
# TS/UI members' generated documentation (for example grip-react's TypeDoc
# HTML dump) — UI documentation is a deferred, separate track. Add a member
# here when it grows a hand-written ``docs/`` reference set (plan step 1.3+).
MEMBERS = (
    "wyred",
    "wyred-contract",
    "wyred-harness",
    "wyred-kicad",
    "wyred-parts",
    "wyred-audit",
    "wyred-agent",
    "wyred-bench",
    "wyred-examples",
)

REPO_ROOT = Path(__file__).resolve().parent.parent       # wyred-docs/
WORKSPACE_ROOT = REPO_ROOT.parent                        # the gwz workspace root
DEST_ROOT = REPO_ROOT / "site-src" / "members"

# mkdocs renders markdown; a member's generated HTML is never product
# reference material, so only markdown (and the raster/vector assets a page may
# reference) is aggregated.
DOC_SUFFIXES = {".md"}
ASSET_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}


def split_front_matter(text: str) -> tuple[str, str]:
    """Split a leading YAML front-matter block from the body.

    Returns ``(front_matter, body)`` where ``front_matter`` includes its
    opening and closing ``---`` lines, or ``("", text)`` when the document has
    no front matter. The provenance header is injected *after* front matter so
    page metadata is preserved.
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        return "", text
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n") == "---":
            return "".join(lines[: i + 1]), "".join(lines[i + 1 :])
    return "", text  # unterminated fence -> treat the whole document as body


def provenance_header(member: str, rel: Path) -> str:
    """The header stamped onto every collected markdown page."""
    source = f"{member}/docs/{rel.as_posix()}"
    return (
        "<!-- DO NOT EDIT HERE. Collected by wyred-docs/tools/collect.py. -->\n"
        f"<!-- source: {source} — edit THERE -->\n"
        '!!! info "Collected page"\n'
        f"    source: `{source}` — **edit THERE**, not here. This page is\n"
        "    aggregated read-only into the site at build time.\n\n"
    )


def collect() -> int:
    """Rebuild ``site-src/members/`` from the member ``docs/`` trees.

    Returns the number of markdown pages collected.
    """
    # Regenerate from scratch so pages deleted upstream do not linger.
    if DEST_ROOT.exists():
        shutil.rmtree(DEST_ROOT)
    DEST_ROOT.mkdir(parents=True, exist_ok=True)
    (DEST_ROOT / ".gitkeep").write_text("", encoding="utf-8")

    pages = 0
    for member in MEMBERS:
        docs_dir = WORKSPACE_ROOT / member / "docs"
        if not docs_dir.is_dir():
            continue
        for src in sorted(p for p in docs_dir.rglob("*") if p.is_file()):
            suffix = src.suffix.lower()
            if suffix not in DOC_SUFFIXES and suffix not in ASSET_SUFFIXES:
                continue
            rel = src.relative_to(docs_dir)
            dest = DEST_ROOT / member / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if suffix in DOC_SUFFIXES:
                text = src.read_text(encoding="utf-8")
                front, body = split_front_matter(text)
                dest.write_text(
                    front + provenance_header(member, rel) + body,
                    encoding="utf-8",
                )
                pages += 1
            else:
                shutil.copy2(src, dest)
    return pages


def main() -> int:
    pages = collect()
    print(
        f"collect.py: aggregated {pages} page(s) into "
        f"{DEST_ROOT.relative_to(REPO_ROOT)}/"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
