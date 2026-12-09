"""Decision log validator.

A decision log is a markdown file of entries like::

    ## D-001: Use fast-forward-only landing
    - Date: 2026-01-15
    - Decision: PRs land only by fast-forward, through the reviewer.
    - Why: Linear history makes every landed change traceable to one approval.
    - Owner: repo-owner
    - Reversible: yes

Rules checked:

* every entry heading is ``## D-<number>: <title>``, ids unique and increasing;
* each entry has exactly the fields Date, Decision, Why, Owner, Reversible,
  each non-empty;
* Date is a real ISO date (YYYY-MM-DD), not in the future, and dates never go
  backwards;
* Reversible is ``yes`` or ``no`` (an optional note may follow, e.g.
  ``no - data was deleted``).

Text before the first entry (a title, an intro) is ignored.

    python -m govkit.decision_log docs/decisions.md [more.md ...]

Exit codes: 0 valid, 1 problems found, 2 file missing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

FIELDS = ("Date", "Decision", "Why", "Owner", "Reversible")
_HEADING = re.compile(r"^##\s+(.*)$")
_ENTRY = re.compile(r"^D-(\d{3,}):\s+\S.*$")
_FIELD = re.compile(r"^[-*]\s+([A-Za-z]+):\s*(.*)$")
_REVERSIBLE = re.compile(r"^(yes|no)\b", re.IGNORECASE)


@dataclass
class Entry:
    line: int
    number: int | None
    fields: dict[str, tuple[int, str]] = field(default_factory=dict)


def parse(text: str) -> tuple[list[Entry], list[str]]:
    entries: list[Entry] = []
    problems: list[str] = []
    current: Entry | None = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        heading = _HEADING.match(line)
        if heading:
            match = _ENTRY.match(heading.group(1).strip())
            if not match:
                problems.append(f"line {number}: heading must look like '## D-001: Title'")
                current = Entry(number, None)
            else:
                current = Entry(number, int(match.group(1)))
            entries.append(current)
            continue
        if current is None:
            continue
        fld = _FIELD.match(line.strip())
        if fld:
            name, value = fld.group(1).capitalize(), fld.group(2).strip()
            if name not in FIELDS:
                problems.append(f"line {number}: unknown field '{fld.group(1)}'")
            elif name in current.fields:
                problems.append(f"line {number}: duplicate field '{name}'")
            else:
                current.fields[name] = (number, value)
    return entries, problems


def validate(text: str, today: dt.date | None = None) -> list[str]:
    today = today or dt.date.today()
    entries, problems = parse(text)
    if not entries:
        return ["no entries found (expected '## D-001: Title' headings)"]
    last_id = 0
    last_date: dt.date | None = None
    seen: set[int] = set()
    for entry in entries:
        where = f"line {entry.line}"
        if entry.number is not None:
            if entry.number in seen:
                problems.append(f"{where}: duplicate id D-{entry.number:03d}")
            elif entry.number <= last_id:
                problems.append(f"{where}: id D-{entry.number:03d} is not after D-{last_id:03d}")
            seen.add(entry.number)
            last_id = max(last_id, entry.number)
        for name in FIELDS:
            if name not in entry.fields:
                problems.append(f"{where}: missing field '{name}'")
            elif not entry.fields[name][1]:
                problems.append(f"line {entry.fields[name][0]}: field '{name}' is empty")
        if entry.fields.get("Date", (0, ""))[1]:
            line_no, value = entry.fields["Date"]
            try:
                date = dt.date.fromisoformat(value)
            except ValueError:
                problems.append(f"line {line_no}: date '{value}' is not YYYY-MM-DD")
            else:
                if date > today:
                    problems.append(f"line {line_no}: date {value} is in the future")
                if last_date and date < last_date:
                    problems.append(f"line {line_no}: date {value} is earlier than the entry before")
                last_date = date
        if entry.fields.get("Reversible", (0, ""))[1]:
            line_no, value = entry.fields["Reversible"]
            if not _REVERSIBLE.match(value):
                problems.append(f"line {line_no}: Reversible must start with 'yes' or 'no'")
    return problems


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="decision_log", description="Validate decision-log files.")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args(argv)
    status = 0
    for name in args.files:
        path = Path(name)
        if not path.is_file():
            print(f"{name}: not found", file=out)
            return 2
        problems = validate(path.read_text(encoding="utf-8"))
        if problems:
            status = 1
            for problem in problems:
                print(f"{name}: {problem}", file=out)
        else:
            count = len(parse(path.read_text(encoding="utf-8"))[0])
            print(f"{name}: OK ({count} entries)", file=out)
    return status


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
