#!/usr/bin/env python3
"""CLI runner for the 10 verified Gridtrace API recipes bundled with the Team Plugin."""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import subprocess
import sys

RECIPES_DIR = pathlib.Path(__file__).resolve().parent / "recipes"


def available_recipes() -> list[str]:
    return sorted(p.stem for p in RECIPES_DIR.glob("*.py"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List or execute a bundled Gridtrace API recipe.")
    parser.add_argument("recipe", nargs="?", help="Recipe ID to execute (e.g. negative-price-losses).")
    parser.add_argument("--list", action="store_true", help="List available recipe IDs.")
    args = parser.parse_args(argv)

    names = available_recipes()
    if args.list or not args.recipe:
        for name in names:
            script = RECIPES_DIR / f"{name}.py"
            first_line = script.read_text(encoding="utf-8").splitlines()[0].strip('"# ')
            print(f"{name:28s} {first_line}")
        return 0 if args.list else 1
    if args.recipe not in names:
        sys.stderr.write(f"Unknown recipe {args.recipe!r}. Available: {', '.join(names)}\n")
        return 2
    if importlib.util.find_spec("requests") is None:
        sys.stderr.write("Bundled recipes require the 'requests' package. Install it with: pip install requests\n")
        return 1
    proc = subprocess.run([sys.executable, str(RECIPES_DIR / f"{args.recipe}.py")], check=False)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
