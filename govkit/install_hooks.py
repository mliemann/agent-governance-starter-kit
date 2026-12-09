"""Install the kit's git hooks by pointing ``core.hooksPath`` at ``hooks/``.

Works the same on Windows (Git for Windows runs ``sh`` hooks through its
bundled shell), Linux and macOS. No files are copied into ``.git``.

    python -m govkit.install_hooks              # install
    python -m govkit.install_hooks --uninstall  # remove

Exit codes: 0 ok, 2 not a git repo or hooks folder missing.
"""

from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
from pathlib import Path

HOOKS = ("pre-commit", "pre-push")


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="install_hooks", description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args(argv)

    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=args.repo, capture_output=True, text=True
    )
    if result.returncode != 0:
        print("install_hooks: not inside a git repository", file=out)
        return 2
    root = Path(result.stdout.strip())

    if args.uninstall:
        subprocess.run(["git", "config", "--unset", "core.hooksPath"], cwd=root)
        print("hooks uninstalled (core.hooksPath unset)", file=out)
        return 0

    hooks_dir = root / "hooks"
    missing = [h for h in HOOKS if not (hooks_dir / h).is_file()]
    if missing:
        print(f"install_hooks: missing hooks/{', hooks/'.join(missing)}", file=out)
        return 2
    if os.name != "nt":
        for hook in HOOKS:
            path = hooks_dir / hook
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    subprocess.run(["git", "config", "core.hooksPath", "hooks"], cwd=root, check=True)
    print(f"hooks installed: {', '.join(HOOKS)} (core.hooksPath=hooks)", file=out)
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
