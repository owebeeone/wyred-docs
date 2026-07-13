#!/usr/bin/env python3
"""Self-test for the WyredPlanDocs step 3.1 coverage checks.

Proves each coverage check in ``run_doc_tests.py`` is *fail-closed*: it reports
RED when its target is missing and GREEN when the target is complete. It drives
the pure check functions against synthetic fixtures built in a temp directory —
it never touches the real workspace and imports no member code — so the failure
path is exercised for real, not assumed. ``tests/coverage.doctest.md`` runs this
on every doc-test run, so a check that had silently degraded into passing
everything would turn that run red.

Pure standard library; exit 0 iff every assertion held.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_doc_tests as rdt  # noqa: E402  (path set above)

_FAILURES: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        _FAILURES.append(msg)


# --- fixtures ----------------------------------------------------------------

def _make_workspace(root: Path, *, document_audit: bool) -> None:
    """A two-member fake workspace: ``wyred`` (emit) and ``wyred-audit``.

    Each member's README names a ``python3 -m`` entry point. ``wyred`` always
    documents its entry point; ``wyred-audit`` documents its own only when
    ``document_audit`` — the knob the failing world turns off.
    """
    (root / "wyred" / "docs").mkdir(parents=True)
    (root / "wyred" / "README.md").write_text(
        "Run the engine with `python3 -m wyred.emit ...`.\n", encoding="utf-8"
    )
    (root / "wyred" / "docs" / "emit.md").write_text(
        "# emit\n\nInvoke `python3 -m wyred.emit --list` to enumerate boards.\n",
        encoding="utf-8",
    )
    (root / "wyred-audit" / "docs").mkdir(parents=True)
    (root / "wyred-audit" / "README.md").write_text(
        "Audit a tree with `python3 -m wyred_audit ...`.\n", encoding="utf-8"
    )
    body = "# audit CLI\n\n"
    body += (
        "Run `python3 -m wyred_audit --help` for the finding forms.\n"
        if document_audit
        else "This page forgot to document the entry point.\n"
    )
    (root / "wyred-audit" / "docs" / "cli.md").write_text(body, encoding="utf-8")


# A complete code-vocabulary index: every required vocabulary on a linked row.
_INDEX_OK = """# Concepts

## The code-vocabulary index

| vocabulary | example codes | reference |
|---|---|---|
| kicad export | `KEXPORT_ROUNDTRIP_DISAGREE` | [KEXPORT codes](k.md) |
| spice differential | `XCIR_MISMATCH` | [crosscheck](x.md) |
| placement agreement | `PLACEMENT_EDGE_VIOLATION` | [workflow](w.md) |
| bench verdicts | `RAIL_OUT_OF_RANGE` | [verdict codes](v.md) |
| audit findings | `LOCK_VIOLATION` | [finding codes](f.md) |

## The next section
"""


def _make_schemas(schemas_dir: Path, kinds: list[str]) -> None:
    schemas_dir.mkdir(parents=True)
    for k in kinds:
        (schemas_dir / f"{k}.schema.json").write_text("{}", encoding="utf-8")
    # A shared $defs library that must NOT be treated as a kind.
    (schemas_dir / "common.defs.json").write_text("{}", encoding="utf-8")


def _artifact_index(kinds: list[str]) -> str:
    head = "# The artifact-kind index\n\n## The kinds\n\n| kind | schema |\n|---|---|\n"
    return head + "".join(f"| `{k}` | `schemas/{k}.schema.json` |\n" for k in kinds)


# --- the four checks, each proven both ways ----------------------------------

def test_cli_entrypoints() -> None:
    members = ("wyred", "wyred-audit")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _make_workspace(root, document_audit=True)
        r = rdt.check_cli_entrypoints(root, members)
        expect(r.ok, f"cli-entry-points should PASS when all documented: {r.detail} {r.missing}")
        expect(r.check == "cli-entry-points", "check name")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _make_workspace(root, document_audit=False)
        r = rdt.check_cli_entrypoints(root, members)
        expect(not r.ok, "cli-entry-points should FAIL when an entry point is undocumented")
        expect(
            any("wyred_audit" in m for m in r.missing),
            f"cli-entry-points missing should name wyred_audit: {r.missing}",
        )
        expect(
            not any("wyred.emit" in m for m in r.missing),
            f"cli-entry-points must not flag the documented wyred.emit: {r.missing}",
        )


def test_vocab_index() -> None:
    with tempfile.TemporaryDirectory() as td:
        idx = Path(td) / "index.md"
        idx.write_text(_INDEX_OK, encoding="utf-8")
        r = rdt.check_vocabulary_index(idx, rdt._REQUIRED_VOCAB)
        expect(r.ok, f"vocab-index should PASS when all linked: {r.missing}")

        # A required vocabulary absent entirely -> red, naming it.
        idx.write_text(
            _INDEX_OK.replace(
                "| placement agreement | `PLACEMENT_EDGE_VIOLATION` | [workflow](w.md) |\n",
                "",
            ),
            encoding="utf-8",
        )
        r = rdt.check_vocabulary_index(idx, rdt._REQUIRED_VOCAB)
        expect(
            not r.ok and "PLACEMENT" in r.missing,
            f"vocab-index should FAIL when PLACEMENT is absent: {r.missing}",
        )

        # Present but *not* linked (row carries no Markdown link) -> red.
        idx.write_text(
            _INDEX_OK.replace(
                "| bench verdicts | `RAIL_OUT_OF_RANGE` | [verdict codes](v.md) |",
                "| bench verdicts | `RAIL_OUT_OF_RANGE` | verdict codes (no link) |",
            ),
            encoding="utf-8",
        )
        r = rdt.check_vocabulary_index(idx, rdt._REQUIRED_VOCAB)
        expect(
            not r.ok and "bench verdicts" in r.missing,
            f"vocab-index should FAIL when a vocabulary row has no link: {r.missing}",
        )

        # A token present only OUTSIDE the index section must not count as linked.
        outside = "# Concepts\n\nSee [KEXPORT](k.md) far above.\n\n" + _INDEX_OK.replace(
            "| kicad export | `KEXPORT_ROUNDTRIP_DISAGREE` | [KEXPORT codes](k.md) |\n",
            "",
        )
        idx.write_text(outside, encoding="utf-8")
        r = rdt.check_vocabulary_index(idx, rdt._REQUIRED_VOCAB)
        expect(
            not r.ok and "KEXPORT" in r.missing,
            f"vocab-index must only credit links inside the index section: {r.missing}",
        )


def test_artifact_kinds() -> None:
    kinds = ["l1", "l2", "bom"]
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        schemas = root / "schemas"
        _make_schemas(schemas, kinds)
        idx = root / "artifact-kinds.md"

        idx.write_text(_artifact_index(kinds), encoding="utf-8")
        r = rdt.check_artifact_kinds(schemas, idx)
        expect(r.ok, f"artifact-kinds should PASS when every kind has a row: {r.missing}")
        expect(
            "common.defs" not in (r.missing or []),
            "artifact-kinds must not treat common.defs.json as a kind",
        )

        # A schema with no index row -> red, naming the kind.
        idx.write_text(_artifact_index(["l1", "l2"]), encoding="utf-8")
        r = rdt.check_artifact_kinds(schemas, idx)
        expect(
            not r.ok and "bom" in r.missing,
            f"artifact-kinds should FAIL when a kind lacks an index row: {r.missing}",
        )

    # Missing inputs fail closed rather than passing vacuously.
    with tempfile.TemporaryDirectory() as td:
        r = rdt.check_artifact_kinds(Path(td) / "nope", Path(td) / "nope.md")
        expect(not r.ok, "artifact-kinds should FAIL when the schemas dir is absent")


# A member doc page whose links all survive aggregation: in-docs pages and
# anchors, an external URL, an in-docs image — plus ``](`` decoys inside a
# fence and inside inline code, which must be display text, not links.
_LINKS_OK = """# emit

See [artifacts](artifacts.md), [flags](emit.md#flags), and [top](#top).
External: [mkdocs](https://www.mkdocs.org/). Diagram: ![d](img/d.png).

```console
$ echo "[not a link](../../escape-in-fence.md)"
```

Inline code is display too: `[not a link](../escape-in-code.md)`.
"""

# The class of link that broke the site: workspace/repo-relative paths that
# resolve in the member repo but escape docs/ (the contract, a source file),
# plus an in-docs target of a kind the collector does not aggregate.
_LINKS_BAD = """# page

[contract](../../wyred-contract/EMIT_CONTRACT.md) and
[source](../src/wyred/emit.py) and [raw notes](notes.txt).
"""


def test_member_doc_links() -> None:
    members = ("wyred",)
    with tempfile.TemporaryDirectory() as td:
        docs = Path(td) / "wyred" / "docs"
        (docs / "sub").mkdir(parents=True)
        (docs / "emit.md").write_text(_LINKS_OK, encoding="utf-8")
        # An upward link that still lands inside docs/ is fine.
        (docs / "sub" / "deep.md").write_text("[up](../emit.md)\n", encoding="utf-8")
        r = rdt.check_member_doc_links(Path(td), members)
        expect(r.ok, f"member-doc-links should PASS when links stay in docs/: {r.missing}")
        expect(r.check == "member-doc-links", "check name")

    with tempfile.TemporaryDirectory() as td:
        docs = Path(td) / "wyred" / "docs"
        docs.mkdir(parents=True)
        (docs / "index.md").write_text(_LINKS_BAD, encoding="utf-8")
        r = rdt.check_member_doc_links(Path(td), members)
        expect(not r.ok, "member-doc-links should FAIL on links that escape docs/")
        expect(
            len(r.missing) == 3,
            f"member-doc-links should flag exactly the three bad links: {r.missing}",
        )
        expect(
            any("EMIT_CONTRACT.md" in m for m in r.missing)
            and any("emit.py" in m for m in r.missing)
            and any("notes.txt" in m for m in r.missing),
            f"member-doc-links should name each offending target: {r.missing}",
        )


def main() -> int:
    for test in (
        test_cli_entrypoints,
        test_vocab_index,
        test_artifact_kinds,
        test_member_doc_links,
    ):
        test()
    if _FAILURES:
        print("coverage-selftest: FAIL")
        for f in _FAILURES:
            print(f"  - {f}")
        return 1
    print("coverage-selftest: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
