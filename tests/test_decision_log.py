from __future__ import annotations

import datetime as dt

from govkit import decision_log
from govkit.decision_log import validate
from tests.conftest import REPO_ROOT, call

TODAY = dt.date(2026, 6, 1)

GOOD = """# Decisions

Intro text is ignored.

## D-001: First
- Date: 2026-01-10
- Decision: Use a lane lock for the GPU box.
- Why: Two eval runs at once gave noisy timings.
- Owner: repo-owner
- Reversible: yes

## D-002: Second
- Date: 2026-02-01
- Decision: Delete the old synthetic dataset.
- Why: The generator replaced it.
- Owner: repo-owner
- Reversible: no - regenerated from seed only
"""


def entry(num="D-003", date="2026-03-01", reversible="yes", drop=None, extra=""):
    fields = {
        "Date": date,
        "Decision": "Something.",
        "Why": "Because.",
        "Owner": "repo-owner",
        "Reversible": reversible,
    }
    if drop:
        fields.pop(drop)
    body = "\n".join(f"- {k}: {v}" for k, v in fields.items())
    return f"\n## {num}: Title\n{body}\n{extra}"


def test_good_log_passes():
    assert validate(GOOD, TODAY) == []


def test_missing_field():
    problems = validate(GOOD + entry(drop="Why"), TODAY)
    assert any("missing field 'Why'" in p for p in problems)


def test_empty_field():
    text = GOOD + entry().replace("- Owner: repo-owner", "- Owner:")
    assert any("field 'Owner' is empty" in p for p in validate(text, TODAY))


def test_bad_heading():
    assert any("heading must look like" in p for p in validate(GOOD + "\n## Decision three\n", TODAY))


def test_duplicate_and_out_of_order_ids():
    assert any("duplicate id D-002" in p for p in validate(GOOD + entry(num="D-002"), TODAY))
    text = GOOD + entry(num="D-005") + entry(num="D-004", date="2026-03-02")
    assert any("is not after D-005" in p for p in validate(text, TODAY))


def test_bad_and_future_and_backwards_dates():
    assert any("not YYYY-MM-DD" in p for p in validate(GOOD + entry(date="03/01/2026"), TODAY))
    assert any("in the future" in p for p in validate(GOOD + entry(date="2027-01-01"), TODAY))
    assert any("earlier than" in p for p in validate(GOOD + entry(date="2026-01-01"), TODAY))


def test_reversible_must_be_yes_or_no():
    assert any("Reversible must" in p for p in validate(GOOD + entry(reversible="maybe"), TODAY))


def test_unknown_and_duplicate_fields():
    problems = validate(GOOD + entry(extra="- Mood: good\n- Why: twice\n"), TODAY)
    assert any("unknown field 'Mood'" in p for p in problems)
    assert any("duplicate field 'Why'" in p for p in problems)


def test_empty_log():
    assert validate("# nothing yet\n", TODAY) == ["no entries found (expected '## D-001: Title' headings)"]


def test_cli(tmp_path):
    good = tmp_path / "good.md"
    good.write_text(GOOD, encoding="utf-8")
    code, out = call(decision_log.run, [str(good)])
    assert code == 0 and "OK (2 entries)" in out
    bad = tmp_path / "bad.md"
    bad.write_text(GOOD + entry(reversible="maybe"), encoding="utf-8")
    code, out = call(decision_log.run, [str(bad)])
    assert code == 1 and "Reversible must" in out
    assert call(decision_log.run, [str(tmp_path / "none.md")])[0] == 2


def test_repo_decision_log_and_template_shape():
    assert validate((REPO_ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")) == []
    template = (REPO_ROOT / "templates" / "decision-log.md").read_text(encoding="utf-8")
    entries, _ = decision_log.parse(template)
    assert len(entries) == 1 and set(entries[0].fields) == set(decision_log.FIELDS)
