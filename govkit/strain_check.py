"""Strain check: refuse heavy runs when the machine is already busy.

Samples CPU, memory and GPU load and compares them with thresholds. Any
metric that cannot be read on this machine (no ``nvidia-smi``, an unusual
OS) is reported as ``unknown`` and does not block, unless ``--strict``.

    python -m govkit.strain_check                       # defaults 85/90/90
    python -m govkit.strain_check --max-cpu 70 --max-gpu 50
    python -m govkit.strain_check --config strain.json  # {"max_cpu": 70, ...}
    python -m govkit.strain_check --sample-file s.json  # fixed sample (tests, demos)

Exit codes: 0 ok to run, 3 too strained, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULTS = {"max_cpu": 85.0, "max_mem": 90.0, "max_gpu": 90.0}
METRICS = ("cpu", "mem", "gpu")


def _run(cmd: list[str], timeout: float = 5.0) -> str | None:
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def sample_cpu() -> float | None:
    """CPU load as a percentage of all cores."""
    if hasattr(os, "getloadavg"):  # Linux, macOS
        try:
            load1, _, _ = os.getloadavg()
        except OSError:
            return None
        return min(100.0, 100.0 * load1 / (os.cpu_count() or 1))
    if platform.system() == "Windows":
        out = _run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average",
            ],
            timeout=15.0,
        )
        try:
            return float(out.strip()) if out and out.strip() else None
        except ValueError:
            return None
    return None


def sample_mem() -> float | None:
    """Memory in use as a percentage of total."""
    system = platform.system()
    if system == "Linux":
        try:
            info = {}
            for line in Path("/proc/meminfo").read_text().splitlines():
                key, value = line.split(":", 1)
                info[key] = float(value.split()[0])
            return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"])
        except (OSError, KeyError, ValueError, ZeroDivisionError):
            return None
    if system == "Windows":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return float(status.dwMemoryLoad)
        return None
    if system == "Darwin":
        total = _run(["sysctl", "-n", "hw.memsize"])
        vm = _run(["vm_stat"])
        if not total or not vm:
            return None
        try:
            page = 4096
            free = 0
            for line in vm.splitlines():
                if "page size of" in line:
                    page = int(line.split("page size of")[1].split()[0])
                if line.startswith(("Pages free", "Pages inactive", "Pages speculative")):
                    free += int(line.split(":")[1].strip().rstrip("."))
            return 100.0 * (1 - free * page / int(total))
        except (ValueError, IndexError, ZeroDivisionError):
            return None
    return None


def sample_gpu() -> float | None:
    """Highest GPU utilisation across NVIDIA GPUs, or None if unavailable."""
    if not shutil.which("nvidia-smi"):
        return None
    out = _run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"])
    if not out:
        return None
    try:
        values = [float(v) for v in out.split()]
    except ValueError:
        return None
    return max(values) if values else None


def sample() -> dict[str, float | None]:
    return {"cpu": sample_cpu(), "mem": sample_mem(), "gpu": sample_gpu()}


def evaluate(
    metrics: dict[str, float | None], limits: dict[str, float], strict: bool = False
) -> tuple[bool, list[str]]:
    """Return (ok, report lines)."""
    ok = True
    lines = []
    for name in METRICS:
        value = metrics.get(name)
        limit = limits[f"max_{name}"]
        if value is None:
            verdict = "BLOCK (strict)" if strict else "skip"
            ok = ok and not strict
            lines.append(f"  {name:<4} unknown   limit {limit:5.1f}%  {verdict}")
            continue
        over = value > limit
        ok = ok and not over
        lines.append(f"  {name:<4} {value:5.1f}%   limit {limit:5.1f}%  {'OVER' if over else 'ok'}")
    return ok, lines


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="strain_check", description="Refuse heavy runs on a busy machine.")
    parser.add_argument("--config", help="JSON file with max_cpu / max_mem / max_gpu")
    parser.add_argument("--max-cpu", type=float)
    parser.add_argument("--max-mem", type=float)
    parser.add_argument("--max-gpu", type=float)
    parser.add_argument("--sample-file", help="read metrics from JSON instead of the machine")
    parser.add_argument("--strict", action="store_true", help="unknown metrics block the run")
    args = parser.parse_args(argv)

    limits = dict(DEFAULTS)
    if args.config:
        try:
            config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"strain_check: cannot read config ({exc.__class__.__name__})", file=out)
            return 2
        for key in DEFAULTS:
            if key in config:
                limits[key] = float(config[key])
    for key in DEFAULTS:
        value = getattr(args, key)
        if value is not None:
            limits[key] = value

    if args.sample_file:
        raw = json.loads(Path(args.sample_file).read_text(encoding="utf-8"))
        metrics = {name: (None if raw.get(name) is None else float(raw[name])) for name in METRICS}
    else:
        metrics = sample()

    ok, lines = evaluate(metrics, limits, args.strict)
    print("strain check:", file=out)
    for line in lines:
        print(line, file=out)
    print("OK to run heavy work." if ok else "TOO STRAINED: wait and retry.", file=out)
    return 0 if ok else 3


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
