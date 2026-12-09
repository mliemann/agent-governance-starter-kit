from __future__ import annotations

import json

from govkit import strain_check
from govkit.strain_check import DEFAULTS, evaluate
from tests.conftest import call


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_under_limits_is_ok():
    ok, lines = evaluate({"cpu": 20.0, "mem": 40.0, "gpu": 5.0}, DEFAULTS)
    assert ok and all("ok" in line for line in lines)


def test_any_metric_over_limit_blocks():
    ok, lines = evaluate({"cpu": 20.0, "mem": 95.0, "gpu": 5.0}, DEFAULTS)
    assert not ok and any("OVER" in line for line in lines)


def test_unknown_gpu_degrades_gracefully():
    ok, lines = evaluate({"cpu": 20.0, "mem": 40.0, "gpu": None}, DEFAULTS)
    assert ok and any("unknown" in line and "skip" in line for line in lines)


def test_strict_blocks_on_unknown():
    ok, _ = evaluate({"cpu": 20.0, "mem": 40.0, "gpu": None}, DEFAULTS, strict=True)
    assert not ok


def test_cli_with_sample_and_flags(tmp_path):
    sample = write(tmp_path / "s.json", {"cpu": 60, "mem": 50, "gpu": None})
    assert call(strain_check.run, ["--sample-file", sample])[0] == 0
    code, out = call(strain_check.run, ["--sample-file", sample, "--max-cpu", "50"])
    assert code == 3 and "TOO STRAINED" in out


def test_cli_config_file(tmp_path):
    sample = write(tmp_path / "s.json", {"cpu": 10, "mem": 70, "gpu": 10})
    config = write(tmp_path / "c.json", {"max_mem": 60})
    assert call(strain_check.run, ["--sample-file", sample, "--config", config])[0] == 3


def test_bad_config_is_usage_error(tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text("{", encoding="utf-8")
    assert call(strain_check.run, ["--config", str(bad)])[0] == 2


def test_live_sample_runs_on_this_os(monkeypatch):
    # nvidia-smi missing must not raise, just return None.
    monkeypatch.setattr(strain_check.shutil, "which", lambda name: None)
    metrics = strain_check.sample()
    assert set(metrics) == {"cpu", "mem", "gpu"}
    assert metrics["gpu"] is None
    for value in (metrics["cpu"], metrics["mem"]):
        assert value is None or 0.0 <= value <= 100.0
