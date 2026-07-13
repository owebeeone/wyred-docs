#!/usr/bin/env python3
"""Publish pipeline for the wyred docs site — PREPARED, never run by an agent.

WyredPlanDocs step 3.2. Publishing the site is a **Gianni-gated account action**;
this script exists so that the one command Gianni runs is written down, reviewed,
and toolchain-isolated — not so that anything automated can publish. It has two
subcommands::

    python3 tools/publish.py build                 # collect + mkdocs build -> site/
    python3 tools/publish.py deploy [--target T]   # publish (Gianni-gated)

``build`` is the ordinary local build (the same collect + ``mkdocs build`` the
doc-tests use); it is safe, ungated, and writes only the git-ignored ``site/``.

``deploy`` is the gated account action. Its gate is **real, not prose**: it
refuses unless a human clears it at an interactive terminal, and there is no
flag, environment variable, or piped-stdin path that satisfies it — so a script,
a CI job, or an agent driving this via a subprocess *cannot* publish. Running
``deploy`` without ``--confirm`` is a safe dry run that prints the plan and does
nothing. The gate is evaluated **before** any build, git, or network action, so
a refused ``deploy --confirm`` has no side effects.

Toolchain isolation: the build/deploy invoke ``.venv/bin/mkdocs`` (mkdocs lives
ONLY in this repo's git-ignored venv — see README.md). Pure standard library
otherwise; nothing here imports member code.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent      # wyred-docs/
VENV_MKDOCS = REPO_ROOT / ".venv" / "bin" / "mkdocs"
TARGETS = ("gh-pages", "wyred.dev")
# The exact phrase a human must type to clear the deploy gate.
CONFIRM_PHRASE = "publish wyred-docs to {target}"


def _venv_mkdocs() -> Path:
    """The venv-local mkdocs, or a clear bootstrap error (never a global mkdocs)."""
    if not VENV_MKDOCS.exists():
        sys.exit(
            f"error: {VENV_MKDOCS} not found. Bootstrap the toolchain first "
            "(see README.md 'Toolchain bootstrap'); mkdocs lives ONLY in this "
            "repo's git-ignored .venv/, never globally."
        )
    return VENV_MKDOCS


def _collect() -> int:
    """Aggregate member docs via tools/collect.py; return the page count."""
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    import collect  # noqa: E402  (workspace-local, path set above)

    return collect.collect()


# --- build (local, ungated) --------------------------------------------------

def do_build() -> int:
    pages = _collect()
    print(f"[build] collected {pages} member page(s) into site-src/members/")
    mkdocs = _venv_mkdocs()
    print(f"[build] {mkdocs} build --clean")
    return subprocess.call([str(mkdocs), "build", "--clean"], cwd=str(REPO_ROOT))


# --- deploy (Gianni-gated) ---------------------------------------------------

def _gate_cleared(target: str) -> tuple[bool, str]:
    """Evaluate the publish gate. True only after interactive human confirmation.

    Two independent barriers, either of which stops an automated caller:
      1. stdin AND stdout must both be real TTYs — this alone defeats a piped
         confirmation, a subprocess driver, a CI runner, and an agent, none of
         which own a controlling terminal;
      2. the human must then type the exact confirmation phrase for the target.
    There is deliberately no ``--yes`` flag and no environment override.
    """
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False, (
            "no interactive terminal (stdin/stdout are not a TTY). Publishing is a "
            "Gianni-gated account action and cannot run from a script, a pipe, CI, "
            "or an agent."
        )
    phrase = CONFIRM_PHRASE.format(target=target)
    print(f"To publish, type this phrase exactly:\n    {phrase}")
    try:
        typed = input("confirm> ").strip()
    except EOFError:
        return False, "end-of-input before confirmation — refusing to publish."
    if typed != phrase:
        return False, "confirmation phrase did not match — refusing to publish."
    return True, "gate cleared by interactive confirmation"


def _print_plan(target: str) -> None:
    print("=" * 72)
    print(f"wyred-docs publish pipeline — target: {target}")
    print("Gianni-gated account action. No agent publishes.")
    print("Once the gate clears, the steps that WOULD run are:")
    if target == "gh-pages":
        print("  1. collect member docs        (tools/collect.py)")
        print("  2. .venv/bin/mkdocs gh-deploy (build + push to the gh-pages branch)")
    else:  # wyred.dev
        print("  1. collect member docs        (tools/collect.py)")
        print("  2. .venv/bin/mkdocs build     (-> site/)")
        print("  3. <wyred.dev deploy command — Gianni configures this>")
    print("=" * 72)


def do_deploy(target: str, confirm: bool) -> int:
    _print_plan(target)

    if not confirm:
        phrase = CONFIRM_PHRASE.format(target=target)
        print(
            "DRY RUN (no --confirm): nothing was published. To publish, re-run "
            "interactively with --confirm and type the phrase when asked:\n"
            f"    {phrase}"
        )
        return 0

    # Gate FIRST — before any build, git, or network action, so a refusal here
    # is provably side-effect-free.
    ok, why = _gate_cleared(target)
    if not ok:
        print(f"GATE: REFUSED — {why}", file=sys.stderr)
        return 3
    print(f"GATE: CLEARED — {why}")

    if target == "wyred.dev":
        print(
            "error: the wyred.dev deploy target is not wired up in this script yet. "
            "Gianni must fill in the real deploy command (rsync / Pages / etc.) "
            "before using --target wyred.dev; refusing to guess.",
            file=sys.stderr,
        )
        return 4

    # gh-pages: the one implemented target — mkdocs' standard deploy.
    pages = _collect()
    print(f"[deploy] collected {pages} member page(s)")
    mkdocs = _venv_mkdocs()
    print(f"[deploy] {mkdocs} gh-deploy")
    return subprocess.call([str(mkdocs), "gh-deploy"], cwd=str(REPO_ROOT))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Prepared (Gianni-gated) publish pipeline for wyred-docs — "
        "an agent cannot clear the deploy gate."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="collect + mkdocs build into site/ (local, ungated)")
    dp = sub.add_parser(
        "deploy", help="publish site/ to a target (Gianni-gated; refuses for agents)"
    )
    dp.add_argument(
        "--target", choices=TARGETS, default="gh-pages",
        help="hosting target (default: gh-pages)",
    )
    dp.add_argument(
        "--confirm", action="store_true",
        help="attempt the real publish — still requires clearing the interactive gate",
    )
    args = ap.parse_args(argv)

    if args.cmd == "build":
        return do_build()
    return do_deploy(args.target, args.confirm)


if __name__ == "__main__":
    raise SystemExit(main())
