"""``python -m govkit <tool> [args]`` dispatches to one of the kit's tools."""

from __future__ import annotations

import sys

from govkit import dashboard, decision_log, install_hooks, land, lane_lock, privacy_scan, strain_check

TOOLS = {
    "scan": privacy_scan.run,
    "lock": lane_lock.run,
    "strain": strain_check.run,
    "land": land.run,
    "decisions": decision_log.run,
    "install-hooks": install_hooks.run,
    "dashboard": dashboard.run,
}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
        print("usage: python -m govkit {" + ",".join(TOOLS) + "} [args]")
        sys.exit(2)
    sys.exit(TOOLS[sys.argv[1]](sys.argv[2:]))


if __name__ == "__main__":
    main()
