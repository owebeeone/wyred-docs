#!/usr/bin/env python3
"""Fail-closed doc-test runner for the wyred documentation site.

WyredPlanDocs step 1.2. Pure standard library — no third-party imports, and no
runtime dependency on any wyred member: member code is exercised only through
the subprocesses this runner spawns. It walks the Markdown under the site
sources (own pages + the member ``docs/`` aggregated by ``tools/collect.py``)
plus this runner's own ``tests/`` self-test, finds the *runnable* command
blocks, executes each one in a scratch sandbox against the live workspace, and
asserts the documented behaviour. A documented command that no longer works is
a red run — docs join the oracle culture (see ``CLAUDE.md``).

Runnable-block convention
-------------------------
* A fenced ``console`` block whose first non-blank line starts with ``"$ "`` is
  RUNNABLE. Every ``"$ "``-led line in the block is a shell command; the
  commands of a block run together under ``set -e -o pipefail`` (so an early
  failure fails the block, and ``cd``/variables carry across the lines a reader
  would paste). A ``console`` block that does *not* open with ``"$ "`` is a
  display-only transcript and is ignored.
* ``# expect: <substring>`` lines inside the block assert that ``<substring>``
  appears in the command output (stdout + stderr concatenated).
* HTML-comment annotations on the line(s) immediately above the opening fence
  tune the run (blank lines between them and the fence are tolerated; the
  closing fence of a preceding block ends the scan, so annotations never leak
  from one block to the next):
    - ``<!-- not-runnable: <reason> -->`` — EXEMPT the block from execution.
      This is the ONLY sanctioned way for a ``"$ "``-led ``console`` block to
      go unrun, and the reason is mandatory (an unexplained exemption is an
      error).
    - ``<!-- cwd: <path> -->`` — run in ``<path>`` instead of the sandbox.
      Resolved against the workspace root, then this repo (see ``resolve_path``).
    - ``<!-- pythonpath: <p1>[:,<p2>...] -->`` — the block's declared member
      context: prepend these paths (same resolution) to ``PYTHONPATH``.
    - ``<!-- expect-fail[: <reason>] -->`` — invert the assertion: the block is
      asserted to FAIL, and the run is green only if the command really does
      fail (non-zero exit, or a ``# expect:`` substring that is absent). This is
      how the committed self-test proves the failure path is live.

Fail-closed
-----------
A block that *looks* runnable but cannot be executed as written — a ``cwd`` or
``pythonpath`` that does not resolve, a ``not-runnable`` with no reason, no
available POSIX shell, a timeout — is an ERROR, never a silent skip. There is
no code path that quietly passes over a runnable block: it is executed,
explicitly and reasonably exempted, or reported.

Coverage checks (WyredPlanDocs step 3.1)
----------------------------------------
Alongside the runnable blocks (which keep the docs' *commands* honest), the
runner runs four mechanical coverage greps that keep the docs' *shape* honest,
and a gap in any of them turns the run red just like a broken command:

* **cli-entry-points** — every ``python3 -m <member>.*`` invocation named in any
  collected member's README has a reference page in that member's ``docs/``.
* **vocab-index** — every public code vocabulary (``KEXPORT``, ``PLACEMENT``,
  ``XCIR``, bench verdicts, audit findings) is linked from the concepts page's
  code-vocabulary index.
* **artifact-kinds** — every ``<kind>.schema.json`` in ``wyred-contract/schemas/``
  has a row in the artifact-kind index.
* **member-doc-links** — no link in a collected member's ``docs/`` escapes that
  member's ``docs/`` tree. Only the ``docs/`` markdown travels into the
  aggregated site, so out-of-site files — the contract, the schemas,
  ``dev-docs/``, source files — are *named* by workspace-relative path in
  inline code, never linked (the "note on links" in
  ``wyred-contract/docs/index.md``); an escaping link 404s in the built site
  and fails ``mkdocs build --strict``, the publish pipeline's gate.

The checks read the source-of-truth directly (member READMEs/docs, the schemas
dir, the concepts index), so a coverage verdict never depends on whether
``tools/collect.py`` has run. ``tests/coverage_selftest.py`` proves each check
goes red on a missing item.

Usage
-----
    python3 tests/run_doc_tests.py             # blocks (site-src/ + tests/) + coverage
    python3 tests/run_doc_tests.py --collect   # aggregate member docs/ first
    python3 tests/run_doc_tests.py --list      # classify blocks, do not run
    python3 tests/run_doc_tests.py --coverage-only   # just the 3.1 coverage checks
    python3 tests/run_doc_tests.py --no-coverage     # blocks only, skip coverage
    python3 tests/run_doc_tests.py site-src/members/wyred   # just one subtree

Exit 0 iff every runnable block behaved as asserted AND every coverage check
passed. ``RUN_DOC_TESTS: PASS`` on the final line is that combined verdict.
"""
from __future__ import annotations

import argparse
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent      # wyred-docs/
WORKSPACE_ROOT = REPO_ROOT.parent                       # the gwz workspace root
DEFAULT_ROOTS = ("site-src", "tests")

# Directories never walked for doc pages (build output, venvs, VCS, caches).
PRUNE_DIRS = {
    ".venv", "site", "__pycache__", ".git", ".mypy_cache", ".pytest_cache",
    "node_modules",
}

# Fence + annotation grammar. Only ``console`` fences are execution candidates;
# ```bash / ```shell blocks are always display-only, so authors can show shell
# freely without opting into execution.
_FENCE_OPEN = re.compile(r"^(?P<ticks>`{3,})\s*console\b")
_ANNOTATION = re.compile(
    r"^<!--\s*(?P<key>[a-z][a-z-]*)\s*(?::\s*(?P<val>.*?))?\s*-->$"
)
_KNOWN_KEYS = {"not-runnable", "cwd", "pythonpath", "expect-fail"}
_COMMAND_PREFIX = "$ "
_EXPECT_PREFIX = "# expect:"

# --- coverage-check grammar (WyredPlanDocs step 3.1) -------------------------
# Four mechanical greps, wired into the run below, that keep the *shape* of the
# site honest (the runnable blocks keep its *commands* honest): every README-
# named CLI entry point has a reference page, every public code vocabulary is
# linked from the concepts index, every schema artifact kind has an index row,
# and no member-doc link escapes its member's docs/ tree. A gap is a red run,
# exactly like a broken command block.

# A ``python3 -m <module>`` invocation. The module's root package identifies the
# owning member (``wyred_bench.card`` -> ``wyred_bench`` -> member ``wyred-bench``),
# which is how a cross-member example (wyred-harness's README naming
# ``python3 -m wyred.emit``) is charged to the member that actually owns the page.
_MODULE_INVOCATION = re.compile(
    r"python3 -m (?P<mod>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*)"
)

# The public code vocabularies plan 3.1 names explicitly. Each must appear on a
# *linked* row of the concepts page's code-vocabulary index. ``PLACEMENT`` is
# here too: it has no dedicated reference page yet (a known step-1.3 gap), but it
# is still required to be linked from the index — to the workflow guide for now.
_REQUIRED_VOCAB = ("KEXPORT", "PLACEMENT", "XCIR", "bench verdicts", "audit findings")
_VOCAB_INDEX_HEADING = "## The code-vocabulary index"

# Files under ``wyred-contract/schemas/`` that are shared ``$defs`` libraries,
# not artifact kinds (``common.defs.json`` is referenced by the per-kind schemas
# but is never a kind of its own). The ``*.schema.json`` glob already excludes
# ``common.defs.json``; the guard is belt-and-braces against a future rename.
_NON_KIND_SCHEMA_STEMS = {"common.defs", "common"}

# Member-doc link convention (the "note on links" in
# ``wyred-contract/docs/index.md``): only a member's own ``docs/`` travels into
# the aggregated site, so a relative link must stay inside that member's
# ``docs/`` tree and target a file kind the collector aggregates; out-of-site
# files are named in inline code, never linked. An inline link target is the
# first token after ``](``; in-page ``#anchors`` and ``scheme:`` URLs are
# exempt. The suffix set mirrors tools/collect.py's DOC_SUFFIXES |
# ASSET_SUFFIXES (kept literal so the pure check functions stay importable
# without tools/ on sys.path).
_INLINE_LINK = re.compile(r"\]\(\s*<?(?P<target>[^)<>\s]+)>?[^)]*\)")
_EXTERNAL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_AGGREGATED_SUFFIXES = {".md", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
_CODE_FENCE = re.compile(r"^\s*(?P<ticks>`{3,}|~{3,})")


class DocTestError(Exception):
    """A block cannot be executed as written — fail-closed, this is an error."""


class Status(Enum):
    PASS = "PASS"     # runnable, executed, behaved as asserted
    XFAIL = "XFAIL"   # asserted to fail (expect-fail), and it did
    EXEMPT = "EXEMPT"  # explicitly + reasonably marked not-runnable
    FAIL = "FAIL"     # executed and did NOT behave as asserted
    ERROR = "ERROR"   # could not be executed as written (fail-closed)


@dataclass
class Block:
    """One runnable ``console`` block extracted from a Markdown page."""

    path: Path
    line: int                                    # 1-based line of opening fence
    commands: list[str] = field(default_factory=list)
    expects: list[str] = field(default_factory=list)
    cwd: str | None = None
    pythonpath: list[str] = field(default_factory=list)
    has_not_runnable: bool = False
    not_runnable_reason: str = ""
    expect_fail: bool = False


@dataclass
class Result:
    block: Block
    status: Status
    detail: str = ""


# --- parsing -----------------------------------------------------------------

def _collect_annotations(lines: list[str], fence_idx: int) -> dict[str, str]:
    """Gather recognised annotations on the lines immediately above a fence.

    Scans upward from just above the fence, skipping blank lines, consuming
    known-annotation HTML comments, and stopping at the first line that is
    neither blank nor a known annotation (a preceding block's closing ```` ```
    ```` fence, prose, or the collector's provenance ``<!-- source: … -->``
    header all stop the scan). The annotation closest to the fence wins on
    duplicate keys.
    """
    ann: dict[str, str] = {}
    i = fence_idx - 1
    while i >= 0:
        stripped = lines[i].strip()
        if not stripped:
            i -= 1
            continue
        m = _ANNOTATION.match(stripped)
        if not m or m.group("key") not in _KNOWN_KEYS:
            break
        ann.setdefault(m.group("key"), (m.group("val") or "").strip())
        i -= 1
    return ann


def _build_block(
    path: Path, fence_line: int, body: list[str], ann: dict[str, str]
) -> Block | None:
    """Build a :class:`Block` from a fence body, or ``None`` if not runnable."""
    first = next((ln for ln in body if ln.strip()), "")
    if not first.startswith(_COMMAND_PREFIX):
        return None                       # display-only transcript; ignored

    block = Block(path=path, line=fence_line)
    if "not-runnable" in ann:
        block.has_not_runnable = True
        block.not_runnable_reason = ann["not-runnable"]
    block.cwd = ann.get("cwd") or None
    if ann.get("pythonpath"):
        block.pythonpath = [
            p.strip() for p in re.split(r"[:,]", ann["pythonpath"]) if p.strip()
        ]
    block.expect_fail = "expect-fail" in ann

    for ln in body:
        if ln.startswith(_COMMAND_PREFIX):
            block.commands.append(ln[len(_COMMAND_PREFIX):])
        elif ln.strip().startswith(_EXPECT_PREFIX):
            block.expects.append(ln.strip()[len(_EXPECT_PREFIX):].strip())
        # everything else is sample output — displayed, never asserted
    return block


def parse_blocks(path: Path) -> list[Block]:
    """Extract every runnable ``console`` block from a Markdown file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks: list[Block] = []
    i, n = 0, len(lines)
    while i < n:
        m = _FENCE_OPEN.match(lines[i])
        if not m:
            i += 1
            continue
        close_re = re.compile(r"^`{" + str(len(m.group("ticks"))) + r",}\s*$")
        j = i + 1
        body: list[str] = []
        while j < n and not close_re.match(lines[j]):
            body.append(lines[j])
            j += 1
        block = _build_block(path, i + 1, body, _collect_annotations(lines, i))
        if block is not None:
            blocks.append(block)
        i = j + 1
    return blocks


# --- execution ---------------------------------------------------------------

def resolve_path(entry: str, *, must_be_dir: bool = True) -> Path:
    """Resolve an annotation path against the workspace root, then this repo.

    Member-authored blocks reference workspace-relative paths (``wyred/src``);
    the runner's own self-test references repo-relative fixtures
    (``tests/fixtures``). Trying both, in that order, resolves each unambiguously
    in practice — and a path that resolves under *neither* raises, so a typo
    fails closed instead of being silently skipped.
    """
    p = Path(entry)
    candidates = [p] if p.is_absolute() else [WORKSPACE_ROOT / p, REPO_ROOT / p]
    for c in candidates:
        if c.exists() and (c.is_dir() or not must_be_dir):
            return c.resolve()
    tried = ", ".join(str(c) for c in candidates)
    kind = "directory" if must_be_dir else "path"
    raise DocTestError(f"{entry!r} does not resolve to an existing {kind} (tried: {tried})")


def _truncate(text: str, limit: int = 4000) -> str:
    text = text.rstrip("\n")
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def _indent(text: str, prefix: str = "    ") -> str:
    return "\n".join(prefix + ln for ln in text.splitlines())


def _failure_report(block: Block, proc: subprocess.CompletedProcess, headline: str) -> str:
    parts = [headline, "commands:"]
    parts += [f"  $ {c}" for c in block.commands]
    if block.expects:
        parts.append("# expect: " + " | ".join(block.expects))
    if proc.stdout.strip():
        parts.append("--- stdout ---")
        parts.append(_truncate(proc.stdout))
    if proc.stderr.strip():
        parts.append("--- stderr ---")
        parts.append(_truncate(proc.stderr))
    return "\n".join(parts)


def run_block(block: Block, block_sandbox: Path, shell: str | None, timeout: float) -> Result:
    """Execute (or exempt) one block and classify the outcome."""
    # Exemption is the only sanctioned non-execution, and it must be justified.
    if block.has_not_runnable:
        if not block.not_runnable_reason.strip():
            return Result(block, Status.ERROR, "not-runnable exemption must state a reason")
        return Result(block, Status.EXEMPT, block.not_runnable_reason.strip())

    if shell is None:
        return Result(block, Status.ERROR, "no POSIX shell (bash/sh) found to execute the block")

    # Fail-closed resolution of the declared execution context.
    try:
        cwd = resolve_path(block.cwd) if block.cwd is not None else block_sandbox
        pythonpath = [str(resolve_path(p)) for p in block.pythonpath]
    except DocTestError as exc:
        return Result(block, Status.ERROR, str(exc))

    env = os.environ.copy()
    # Never write .pyc into member/repo trees when a block imports member code —
    # keeps the working tree of every repo untouched.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if pythonpath:
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(pythonpath + ([existing] if existing else []))
    env["WYRED_DOCS_SANDBOX"] = str(block_sandbox)

    script = "set -e -o pipefail\n" + "\n".join(block.commands) + "\n"
    try:
        proc = subprocess.run(
            [shell, "-c", script],
            cwd=str(cwd), env=env,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return Result(block, Status.ERROR, f"timed out after {timeout:g}s")
    except OSError as exc:
        return Result(block, Status.ERROR, f"could not launch shell {shell!r}: {exc}")

    combined = proc.stdout + proc.stderr
    missing = [s for s in block.expects if s not in combined]
    passed = proc.returncode == 0 and not missing

    if block.expect_fail:
        if passed:
            return Result(
                block, Status.FAIL,
                "expect-fail block unexpectedly PASSED (exit 0 and every # expect: satisfied)",
            )
        return Result(block, Status.XFAIL, f"failed as asserted (exit {proc.returncode})")

    if passed:
        return Result(block, Status.PASS, "exit 0")

    reason = [f"exit {proc.returncode}"]
    if missing:
        reason.append("missing # expect: " + "; ".join(repr(s) for s in missing))
    return Result(block, Status.FAIL, _failure_report(block, proc, "; ".join(reason)))


# --- coverage checks (WyredPlanDocs step 3.1) --------------------------------
# Each check is a pure function over explicit input paths (so the committed
# self-test, tests/coverage_selftest.py, can drive it against synthetic fixtures
# and prove it goes RED on a missing item). Each reads the source-of-truth
# directly — member READMEs/docs, the schemas dir, the concepts index — so a
# coverage verdict never depends on whether ``tools/collect.py`` has run.


@dataclass
class CoverageResult:
    """The outcome of one coverage check. ``ok`` False turns the run red."""

    check: str
    ok: bool
    detail: str = ""
    missing: list[str] = field(default_factory=list)


def _read_text(path: Path) -> str:
    # Coverage greps are ASCII invocations/tokens; a stray byte must not crash a
    # check (that would be an unclassifiable failure), so decode leniently.
    return path.read_text(encoding="utf-8", errors="replace")


def _member_of_module(mod: str) -> str:
    """Owning member directory of a ``python3 -m`` module (``_`` -> ``-``)."""
    return mod.split(".", 1)[0].replace("_", "-")


def _iter_readmes(workspace: Path, members: tuple[str, ...]):
    """Every ``README.md`` inside a collected member's tree (build dirs pruned)."""
    for member in members:
        base = workspace / member
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in PRUNE_DIRS]
            if "README.md" in filenames:
                yield Path(dirpath) / "README.md"


def _doc_documents_invocation(docs_dir: Path, mod: str) -> bool:
    """True iff some ``*.md`` under ``docs_dir`` shows ``python3 -m <mod>``.

    The match is boundary-guarded so ``wyred.emit`` is not satisfied by a page
    that only mentions a hypothetical ``wyred.emitter``.
    """
    pat = re.compile(r"python3 -m " + re.escape(mod) + r"(?![\w.])")
    if not docs_dir.is_dir():
        return False
    for md in docs_dir.rglob("*.md"):
        if pat.search(_read_text(md)):
            return True
    return False


def check_cli_entrypoints(workspace: Path, members: tuple[str, ...]) -> CoverageResult:
    """Every ``python3 -m <member>.*`` named in any member README has a page.

    Demand: the union of module invocations across the collected members'
    READMEs, kept only when the module's root package maps to a collected member
    (this drops non-member modules such as ``taut.cli``). Supply: the owning
    member's own ``docs/`` must document the invocation.
    """
    member_set = set(members)
    invocations: dict[str, str] = {}  # module -> a README that names it
    for readme in _iter_readmes(workspace, members):
        rel = readme.relative_to(workspace)
        for m in _MODULE_INVOCATION.finditer(_read_text(readme)):
            mod = m.group("mod")
            if _member_of_module(mod) in member_set:
                invocations.setdefault(mod, str(rel))

    missing: list[str] = []
    for mod in sorted(invocations):
        docs_dir = workspace / _member_of_module(mod) / "docs"
        if not _doc_documents_invocation(docs_dir, mod):
            missing.append(
                f"python3 -m {mod}  (named in {invocations[mod]}; "
                f"no reference page in {_member_of_module(mod)}/docs/)"
            )

    ok = not missing
    detail = (
        f"{len(invocations)} README-named entry point(s); all have a reference page"
        if ok
        else f"{len(missing)}/{len(invocations)} entry point(s) without a reference page"
    )
    return CoverageResult("cli-entry-points", ok, detail, missing)


def _extract_section(text: str, heading: str) -> str:
    """The lines of a ``##`` section, from its heading to the next ``## `` one."""
    out: list[str] = []
    inside = False
    for ln in text.splitlines():
        if not inside:
            if ln.strip() == heading:
                inside = True
                out.append(ln)
            continue
        if ln.startswith("## "):
            break
        out.append(ln)
    return "\n".join(out)


def check_vocabulary_index(concepts_index: Path, required: tuple[str, ...]) -> CoverageResult:
    """Every required code vocabulary is on a *linked* row of the index.

    "Linked from the index" is read literally: within the concepts page's
    code-vocabulary index section, a line carrying the vocabulary's identifying
    token must also carry a Markdown link ``](``.
    """
    if not concepts_index.is_file():
        return CoverageResult(
            "vocab-index", False,
            f"concepts index not found: {concepts_index}", [str(concepts_index)],
        )
    section = _extract_section(_read_text(concepts_index), _VOCAB_INDEX_HEADING)
    if not section.strip():
        return CoverageResult(
            "vocab-index", False,
            f"section {_VOCAB_INDEX_HEADING!r} not found in {concepts_index.name}",
            list(required),
        )
    lines = section.splitlines()
    missing = [v for v in required if not any(v in ln and "](" in ln for ln in lines)]
    ok = not missing
    detail = (
        f"{len(required)} code vocabulary(ies) linked from the index"
        if ok
        else f"{len(missing)} code vocabulary(ies) not linked from the index"
    )
    return CoverageResult("vocab-index", ok, detail, missing)


def _schema_kinds(schemas_dir: Path) -> list[str]:
    """Artifact-kind names in a schemas dir (``<kind>.schema.json``, minus defs)."""
    kinds = []
    for p in sorted(schemas_dir.glob("*.schema.json")):
        stem = p.name[: -len(".schema.json")]
        if stem in _NON_KIND_SCHEMA_STEMS or "." in stem:
            continue
        kinds.append(stem)
    return kinds


def check_artifact_kinds(schemas_dir: Path, artifact_index: Path) -> CoverageResult:
    """Every artifact kind in the schemas dir has a row in the artifact-kind index.

    The kind list is taken live from ``schemas/*.schema.json`` (not a hand-kept
    list), so a new schema with no index row turns the run red. A row for kind
    ``k`` is a table row whose first cell is exactly ```` `k` ````.
    """
    if not schemas_dir.is_dir():
        return CoverageResult(
            "artifact-kinds", False,
            f"schemas dir not found: {schemas_dir}", [str(schemas_dir)],
        )
    if not artifact_index.is_file():
        return CoverageResult(
            "artifact-kinds", False,
            f"artifact-kind index not found: {artifact_index}", [str(artifact_index)],
        )
    kinds = _schema_kinds(schemas_dir)
    idx = _read_text(artifact_index)
    missing = [
        k for k in kinds
        if not re.search(r"^\|\s*`" + re.escape(k) + r"`\s*\|", idx, re.M)
    ]
    ok = not missing
    detail = (
        f"all {len(kinds)} schema kind(s) have an index row"
        if ok
        else f"{len(missing)}/{len(kinds)} schema kind(s) without an index row"
    )
    return CoverageResult("artifact-kinds", ok, detail, missing)


def _strip_code(text: str) -> str:
    """The page minus fenced blocks and inline code spans.

    A ``](…)`` inside a fence or backticks is display text, not a rendered
    link, so the link check must never read one.
    """
    kept: list[str] = []
    fence: str | None = None  # the ticks that opened the current block
    for ln in text.splitlines():
        m = _CODE_FENCE.match(ln)
        if fence is not None:
            if m and m.group("ticks")[0] == fence[0] and len(m.group("ticks")) >= len(fence):
                fence = None
            continue
        if m:
            fence = m.group("ticks")
            continue
        kept.append(re.sub(r"`[^`\n]*`", "``", ln))
    return "\n".join(kept)


def _link_violation(target: str, page_dir: str) -> str | None:
    """Why ``target`` breaks after aggregation, or ``None`` when it is fine.

    ``page_dir`` is the linking page's directory relative to its member's
    ``docs/`` root (``"."`` for a page at the root).
    """
    if target.startswith("#") or _EXTERNAL_SCHEME.match(target):
        return None  # in-page anchor / external URL
    path = target.split("#", 1)[0]
    if not path:
        return None
    if path.startswith("/"):
        return "absolute path; does not survive aggregation into the site"
    resolved = posixpath.normpath(posixpath.join(page_dir, path))
    if resolved == ".." or resolved.startswith("../"):
        return (
            "escapes the member docs/ tree; name out-of-site files by "
            "workspace-relative path in inline code instead"
        )
    if posixpath.splitext(resolved)[1].lower() not in _AGGREGATED_SUFFIXES:
        return "targets a file kind the collector does not aggregate"
    return None


def check_member_doc_links(workspace: Path, members: tuple[str, ...]) -> CoverageResult:
    """No member-doc link breaks when its page is aggregated into the site.

    A relative link in a member's ``docs/`` page must resolve inside that
    member's ``docs/`` tree and target an aggregated file kind; out-of-site
    material (the contract, the schemas, ``dev-docs/``, source files) is named
    in inline code, never linked. In-page anchors and ``scheme:`` URLs are
    exempt, and code fences / inline code are stripped first so example
    markdown cannot false-positive.
    """
    pages = 0
    missing: list[str] = []
    for member in members:
        docs_dir = workspace / member / "docs"
        if not docs_dir.is_dir():
            continue
        for md in sorted(docs_dir.rglob("*.md")):
            pages += 1
            rel = md.relative_to(docs_dir).as_posix()
            page_dir = posixpath.dirname(rel) or "."
            for m in _INLINE_LINK.finditer(_strip_code(_read_text(md))):
                target = m.group("target")
                why = _link_violation(target, page_dir)
                if why:
                    missing.append(f"{member}/docs/{rel}: link ({target}) {why}")
    ok = not missing
    detail = (
        f"{pages} member doc page(s); every link survives aggregation"
        if ok
        else f"{len(missing)} link(s) that break in the aggregated site"
    )
    return CoverageResult("member-doc-links", ok, detail, missing)


def run_coverage() -> list[CoverageResult]:
    """Run all four coverage checks against the live workspace, fail-closed."""
    try:
        members = _members()
    except DocTestError as exc:
        return [CoverageResult("cli-entry-points", False, str(exc), [str(exc)])]
    return [
        check_cli_entrypoints(WORKSPACE_ROOT, members),
        check_vocabulary_index(
            REPO_ROOT / "site-src" / "concepts" / "index.md", _REQUIRED_VOCAB
        ),
        check_artifact_kinds(
            WORKSPACE_ROOT / "wyred-contract" / "schemas",
            WORKSPACE_ROOT / "wyred-contract" / "docs" / "artifact-kinds.md",
        ),
        check_member_doc_links(WORKSPACE_ROOT, members),
    ]


# --- walking + orchestration -------------------------------------------------

def iter_markdown(root: Path):
    if root.is_file():
        if root.suffix.lower() == ".md":
            yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in PRUNE_DIRS)
        for fn in sorted(filenames):
            if fn.lower().endswith(".md"):
                yield Path(dirpath) / fn


def _relpath(p: Path) -> str:
    try:
        return str(p.relative_to(WORKSPACE_ROOT))
    except ValueError:
        return str(p)


def _resolve_root(r: str) -> Path | None:
    p = Path(r)
    for c in ([p] if p.is_absolute() else [Path.cwd() / p, REPO_ROOT / p]):
        if c.exists():
            return c.resolve()
    return None


def _run_collect() -> None:
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    try:
        import collect  # type: ignore
    except ImportError as exc:
        print(f"warning: --collect could not import tools/collect.py: {exc}", file=sys.stderr)
        return
    pages = collect.collect()
    print(f"[collect] aggregated {pages} member page(s) into site-src/members/")


def _members() -> tuple[str, ...]:
    """The collected member list — the single source of truth in collect.py.

    Fail-closed: if the list cannot be loaded, coverage cannot know which
    members to check, so it is an error rather than a vacuous pass.
    """
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    try:
        import collect  # type: ignore
    except Exception as exc:  # pragma: no cover - defensive
        raise DocTestError(
            f"coverage: cannot import tools/collect.py for the member list: {exc}"
        )
    return tuple(collect.MEMBERS)


def _print_listing(blocks: list[Block]) -> None:
    for b in blocks:
        if b.has_not_runnable:
            kind = f"EXEMPT ({b.not_runnable_reason or 'NO REASON — will error'})"
        elif b.expect_fail:
            kind = "RUN (expect-fail)"
        else:
            kind = "RUN"
        extra = []
        if b.cwd:
            extra.append(f"cwd={b.cwd}")
        if b.pythonpath:
            extra.append("pythonpath=" + ":".join(b.pythonpath))
        if b.expects:
            extra.append(f"expects={len(b.expects)}")
        suffix = ("  [" + ", ".join(extra) + "]") if extra else ""
        print(f"{kind:<34} {_relpath(b.path)}:{b.line}{suffix}")


def _report_blocks(results: list[Result], verbose: bool) -> bool:
    """Print the runnable-block table + tally; return True iff none FAIL/ERROR."""
    tally = {s: 0 for s in Status}
    for r in results:
        tally[r.status] += 1
        loc = f"{_relpath(r.block.path)}:{r.block.line}"
        line = f"  [{r.status.value:<6}] {loc}"
        if r.status is Status.PASS:
            print(f"{line}  {r.detail}" if verbose else line)
        elif r.status in (Status.XFAIL, Status.EXEMPT):
            print(f"{line}  {r.detail}")
        else:  # FAIL / ERROR
            print(line)
            print(_indent(r.detail, "      "))
    print("-" * 72)
    print(f"run_doc_tests: {len(results)} runnable block(s)")
    for s in (Status.PASS, Status.XFAIL, Status.EXEMPT, Status.FAIL, Status.ERROR):
        print(f"  {s.value:<6} {tally[s]}")
    ok = tally[Status.FAIL] == 0 and tally[Status.ERROR] == 0
    print(f"  blocks: {'PASS' if ok else 'FAIL'}")
    return ok


def _report_coverage(results: list[CoverageResult]) -> bool:
    """Print the coverage table; return True iff every check is ok."""
    print("=" * 72)
    print("coverage checks (WyredPlanDocs 3.1)")
    all_ok = True
    for r in results:
        mark = "ok" if r.ok else "MISSING"
        print(f"  [{mark:<7}] {r.check:<16} {r.detail}")
        if not r.ok:
            all_ok = False
            for item in r.missing:
                print(f"            - {item}")
    print(f"  coverage: {'PASS' if all_ok else 'FAIL'}")
    return all_ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fail-closed doc-test runner for the wyred site.")
    ap.add_argument("roots", nargs="*", help="files/dirs to walk (default: site-src/ + tests/)")
    ap.add_argument("--collect", action="store_true",
                    help="run tools/collect.py first so collected member docs are included")
    ap.add_argument("--list", dest="list_only", action="store_true",
                    help="classify runnable blocks and exit without executing")
    ap.add_argument("--no-coverage", action="store_true",
                    help="skip the WyredPlanDocs 3.1 coverage checks")
    ap.add_argument("--coverage-only", action="store_true",
                    help="run only the coverage checks (skip block execution)")
    ap.add_argument("--keep-sandbox", action="store_true", help="do not delete the scratch sandbox")
    ap.add_argument("--timeout", type=float, default=300.0, help="per-block timeout in seconds")
    ap.add_argument("-v", "--verbose", action="store_true", help="show detail on passing blocks too")
    args = ap.parse_args(argv)

    if args.collect:
        _run_collect()

    # Coverage-only: no file walking, no sandbox — just the coverage greps.
    if args.coverage_only:
        cov_ok = _report_coverage(run_coverage())
        print(f"RUN_DOC_TESTS: {'PASS' if cov_ok else 'FAIL'}")
        return 0 if cov_ok else 1

    root_paths: list[Path] = []
    for r in (args.roots or list(DEFAULT_ROOTS)):
        rp = _resolve_root(r)
        if rp is None:
            print(f"error: root not found: {r}", file=sys.stderr)
            return 2
        root_paths.append(rp)

    seen: set[Path] = set()
    files: list[Path] = []
    for rp in root_paths:
        for f in iter_markdown(rp):
            rf = f.resolve()
            if rf not in seen:
                seen.add(rf)
                files.append(rf)
    if not files:
        print("error: no .md files found under: " + ", ".join(map(str, root_paths)), file=sys.stderr)
        return 2

    blocks: list[Block] = []
    for f in sorted(files):
        blocks.extend(parse_blocks(f))

    if args.list_only:
        _print_listing(blocks)
        return 0

    blocks_ok = True
    if blocks:
        shell = shutil.which("bash") or shutil.which("sh")
        sandbox_root = Path(tempfile.mkdtemp(prefix="wyred-doctest-"))
        results: list[Result] = []
        try:
            for idx, block in enumerate(blocks):
                block_dir = sandbox_root / f"blk{idx:03d}_{block.path.stem}"
                block_dir.mkdir(parents=True, exist_ok=True)
                results.append(run_block(block, block_dir, shell, args.timeout))
            blocks_ok = _report_blocks(results, args.verbose)
        finally:
            failed = any(r.status in (Status.FAIL, Status.ERROR) for r in results)
            if args.keep_sandbox or failed:
                print(f"[sandbox kept] {sandbox_root}")
            else:
                shutil.rmtree(sandbox_root, ignore_errors=True)
    else:
        print("run_doc_tests: no runnable blocks found under the given roots")

    cov_ok = True
    if not args.no_coverage:
        cov_ok = _report_coverage(run_coverage())

    overall = blocks_ok and cov_ok
    print(f"RUN_DOC_TESTS: {'PASS' if overall else 'FAIL'}")
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(main())
