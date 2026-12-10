"""Governance dashboard: one static HTML page, no dependencies, no JavaScript.

Shows lane locks, the latest privacy scan (classes and locations only), the
landing queue with each PR's approval and fast-forward status, and the
decision log with its validation result.

    python -m govkit.dashboard --demo --out site/index.html      # synthetic demo
    python -m govkit.dashboard --out governance.html \\
        --repo . --approvals ~/.govkit/approvals.json --decisions docs/decisions.md

In live mode the page reads your lock folder (``$GOVKIT_LOCK_DIR``), scans
the repo's tracked files (with ``$GOVKIT_TERMS_FILE`` if set), and reads the
approvals and decision log you point it at. Generated pages from live mode
describe your own machine: keep them out of git (``governance.html`` is in
``.gitignore``).
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import sys
import time
from pathlib import Path

from govkit import decision_log, demo_data, lane_lock, privacy_scan

SITE_URL = "https://marlonliemann.com"

CSS = """
:root{color-scheme:light;--background:#F6F1E7;--surface:#FBF8F1;--text:#141A26;
--text-secondary:#4A4F5C;--accent:#7A5C14;--accent-2:#1F6F5C;--on-accent:#F6F1E7;
--ornament:#C9A24A;--separator:#8A7440;--alert:#9B2C2C;--w:2px;--page:72rem;
--gutter:clamp(1rem,4vw,2.5rem);
--font-display:"Josefin Sans",ui-sans-serif,system-ui,sans-serif;
--font-body:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--background:#0E1726;
--surface:#16213A;--text:#F3EDE0;--text-secondary:#C9C2B3;--accent:#E0C27A;
--accent-2:#4FA88C;--on-accent:#0E1726;--ornament:#D4B060;--separator:#8C7A52;--alert:#F08A8A}}
*,*:before,*:after{box-sizing:border-box}
body{margin:0;background:var(--background);color:var(--text);font-family:var(--font-body);
font-size:1.0625rem;line-height:1.6}
main,header,footer{max-width:var(--page);margin:0 auto;padding:0 var(--gutter)}
header{padding-top:2.5rem}
h1,h2,h3{font-family:var(--font-display);font-weight:600;line-height:1.15;margin:0 0 .5em}
h1{font-size:clamp(2rem,1.3rem + 3vw,3.4rem);letter-spacing:.01em}
h2{font-size:clamp(1.35rem,1.1rem + 1vw,1.8rem);display:flex;align-items:center;gap:.8rem}
a{color:var(--accent);text-underline-offset:.2em;text-decoration-thickness:1px}
a:hover{text-decoration-thickness:2px}
.kicker{font-family:var(--font-display);letter-spacing:.12em;text-transform:uppercase;
color:var(--accent-2);font-size:.85rem;font-weight:600;margin:0 0 .35rem}
.lede{color:var(--text-secondary);max-width:46rem;margin:0}
.rule{height:var(--w);background:var(--ornament);margin:1.6rem 0 2rem;border:0}
.numeral{border:1px solid var(--ornament);min-width:2.4rem;height:2.4rem;display:inline-grid;
place-items:center;padding:0 .35rem;color:var(--accent);letter-spacing:.08em;font-size:1rem}
.tiles{list-style:none;margin:0 0 2.5rem;padding:0;display:grid;gap:1.5rem;
grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr))}
.tile{border-left:var(--w) solid var(--ornament);padding-left:1rem}
.tile .value{font-family:var(--font-display);font-size:clamp(2.2rem,1.8rem + 1.5vw,3rem);
font-weight:600;line-height:1;color:var(--accent)}
.tile .label{font-family:var(--font-display);letter-spacing:.1em;text-transform:uppercase;
font-size:.85rem;color:var(--text-secondary)}
section{margin:0 0 3rem}
.frame{background:var(--surface);border:1px solid var(--separator);overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.95rem}
th{font-family:var(--font-display);letter-spacing:.1em;text-transform:uppercase;font-size:.8rem;
text-align:left;color:var(--text-secondary);font-weight:600;border-bottom:var(--w) solid var(--ornament)}
th,td{padding:.6rem .9rem;vertical-align:top}
tr+tr td{border-top:1px solid color-mix(in srgb,var(--separator) 35%,transparent)}
code{font-size:.9em}
.pill{display:inline-block;font-family:var(--font-display);letter-spacing:.1em;text-transform:uppercase;
font-size:.75rem;font-weight:600;padding:.15rem .55rem;border:1px solid currentColor;white-space:nowrap}
.ok{color:var(--accent-2)}.warn{color:var(--accent)}.bad{color:var(--alert)}.muted{color:var(--text-secondary)}
.nowrap{white-space:nowrap}
.scenario{max-width:46rem;margin:1rem 0 0;padding:.8rem 1rem;border-left:var(--w) solid var(--ornament);
background:var(--surface);color:var(--text-secondary);font-size:.95rem}
.note{color:var(--text-secondary);font-size:.92rem;margin:.75rem 0 0}
footer{color:var(--text-secondary);font-size:.95rem;padding-bottom:2.5rem}
.term{font-family:var(--font-body);font-size:.8rem;font-weight:400;letter-spacing:0;
text-transform:none;color:var(--text-secondary)}
th .term{display:block;margin-top:.15rem}
.explain{display:grid;gap:1.25rem 2rem;margin:1.5rem 0 0;
grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))}
.explain h2{font-size:1.15rem;margin:0 0 .3rem}
.explain p{margin:0}
.intro{max-width:46rem;margin:0 0 1rem}
.glossary{max-width:46rem;margin:0}
.glossary dt{font-weight:600;margin-top:.6rem}
.glossary dd{margin:0;color:var(--text-secondary)}
@media print{.frame{background:none}}
"""


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def pill(text: str, tone: str, title: str = "") -> str:
    tip = f' title="{esc(title)}"' if title else ""
    return f'<span class="pill {tone}"{tip}>{esc(text)}</span>'


def th(label: str, term: str = "", title: str = "") -> str:
    """A plain column header, with the technical term in small text under it."""
    tip = f' title="{esc(title)}"' if title else ""
    small = f'<span class="term">{esc(term)}</span>' if term else ""
    return f"<th{tip}>{esc(label)}{small}</th>"


# Plain words for each kind of privacy finding (the scanner's class names stay visible).
KIND_PLAIN = {
    "api-key": "an access key or token, like a password for a service",
    "private-key": "a private encryption key",
    "email": "an email address",
    "ip-address": "a network address of a machine",
    "home-path": "a folder path that includes a person's user name",
    "private-hostname": "the name of a private machine or server",
    "phone": "a phone number",
    "personal-term": "a name or word from the personal list kept outside the repo",
    "identity": "a commit made with an email address that is not on the allowed list",
}

def _ago(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 90:
        return f"{seconds}s ago"
    if seconds < 90 * 60:
        return f"{seconds // 60} min ago"
    return f"{seconds / 3600:.1f} h ago"


# ------------------------------------------------------------------ sections


def lanes_section(locks: list[tuple[str, lane_lock.Lock | None]], now: float) -> tuple[str, int]:
    rows = []
    held = 0
    for lane, lock in locks:
        if lock is None:
            rows.append(
                f"<tr><td><code>{esc(lane)}</code></td>"
                f"<td>{pill('free', 'ok', 'No sign up: the machine is free to use.')}</td>"
                '<td class="muted">-</td><td class="muted">-</td><td class="muted">-</td></tr>'
            )
            continue
        stale = lock.is_stale(now)
        held += 0 if stale else 1
        state = (
            pill("stale", "bad", "Past its expiry time, often from a crashed run. Not removed automatically.")
            if stale
            else pill("held", "warn", "In use. Other agents are turned away until it is released.")
        )
        rows.append(
            f"<tr><td><code>{esc(lane)}</code></td><td>{state}</td><td>{esc(lock.owner)}</td>"
            f"<td>{esc(lock.purpose)}</td><td>{esc(_ago(now - lock.acquired_at))} "
            f'<span class="muted" title="time to live (TTL): how long the sign is valid">'
            f"(expires after {lock.ttl_seconds // 60} min)</span></td></tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="5" class="muted">No lanes locked.</td></tr>')
    body = (
        '<p class="intro">Before heavy work, an agent puts up a "machine in use" sign: who holds '
        "it, why, and when it expires. A second agent is turned away until the sign comes down. "
        "A separate strain check also refuses to start heavy work when the machine is already "
        "busy (by default: processor over 85%, memory over 90% or graphics card over 90%).</p>"
        '<div class="frame"><table><thead><tr>'
        + th("Machine", "lane")
        + th("Status")
        + th("Held by", "owner")
        + th("Why", "purpose")
        + th("Since", "taken")
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
        '<p class="note">A sign past its expiry time is marked stale. It is shown, never quietly '
        "removed: taking it over needs an explicit <code>--take-over-stale</code> flag, which "
        "goes into the agent's report.</p>"
    )
    return body, held


def scan_section(findings: list[privacy_scan.Finding], scope: str) -> str:
    if findings:
        rows = "".join(
            f"<tr><td><code>{esc(f.location)}</code></td><td>{pill(f.kind, 'bad')} "
            f'<span class="muted">{esc(KIND_PLAIN.get(f.kind, ""))}</span></td></tr>'
            for f in findings
        )
        status = pill(f"{len(findings)} finding(s): push blocked", "bad")
    else:
        rows = '<tr><td colspan="2" class="muted">No findings.</td></tr>'
        status = pill("clean", "ok")
    return (
        '<p class="intro">Before every commit and push, a privacy check looks for secrets and '
        "personal details: access keys, email addresses, machine addresses, personal folder "
        "paths, and names from a private list kept outside the code. If it finds one, the push "
        "is stopped.</p>"
        f'<p>{status} <span class="muted">What was checked: {esc(scope)}</span></p>'
        '<div class="frame"><table><thead><tr>'
        + th("Where it was found", "file:line")
        + th("What kind", "class")
        + "</tr></thead><tbody>"
        + rows
        + "</tbody></table></div>"
        '<p class="note">The page shows where something was found and what kind it is, never '
        "the value itself. The check never prints what it found, so this page is safe to share.</p>"
    )


def landing_section(prs: list[dict], approvals: list[dict]) -> tuple[str, int]:
    approved = {(a.get("repo"), a.get("pr")): a for a in approvals if a.get("approved_by")}
    rows = []
    waiting = 0
    for pr in prs:
        record = approved.get((pr["repo"], pr["pr"]))
        approval = (
            pill("approved", "ok", "A person recorded an approval for this exact change.")
            + f' <span class="muted">by {esc(record["approved_by"])}</span>'
            if record
            else pill("awaiting approval", "warn", "No person has approved this change yet.")
        )
        ff = (
            pill("fast-forward", "ok", "Goes in exactly as reviewed. Nothing is rewritten or merged on top.")
            if pr.get("fast_forward")
            else pill(
                "needs rebase",
                "bad",
                "The main line moved since this change was made. The agent must redo it on top "
                "of the latest version (rebase) and get it checked again.",
            )
        )
        scan = (
            pill("clean", "ok", "The privacy check found nothing.")
            if pr.get("scan_clean")
            else pill("findings", "bad", "The privacy check found something sensitive.")
        )
        ready = record and pr.get("fast_forward") and pr.get("scan_clean")
        if not record:
            waiting += 1
        verdict = (
            pill("ready to land", "ok", "Approved, goes in as reviewed, privacy check clean.")
            if ready
            else pill("blocked", "bad", "At least one of the three checks is not met.")
        )
        rows.append(
            f"<tr><td>{esc(pr['repo'])} <strong>#{esc(pr['pr'])}</strong><br>"
            f'<code class="muted">{esc(pr["head"])}</code></td>'
            f"<td>{approval}</td><td>{ff}</td><td>{scan}</td><td>{verdict}</td></tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="5" class="muted">No open PRs listed.</td></tr>')
    body = (
        '<p class="intro">Agents propose changes as pull requests. A change goes into the main '
        "code only when a person has approved it and the checks are clean. It must also be a "
        '"fast-forward": it goes in exactly as reviewed, with nothing rewritten or merged on top.</p>'
        '<div class="frame"><table><thead><tr>'
        + th("Proposed change", "pull request")
        + th("Person's approval", "approval")
        + th("Goes in as reviewed?", "history: fast-forward only")
        + th("Privacy check", "privacy scan")
        + th("Result", "reviewer verdict")
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
        '<p class="note">Only the reviewer lands a change, and only when all three hold: a '
        "recorded approval from a person naming that repository and pull request, a "
        "fast-forward, and a clean privacy check.</p>"
    )
    return body, waiting


def decisions_section(text: str) -> tuple[str, int]:
    entries, _ = decision_log.parse(text)
    problems = decision_log.validate(text) if entries else []
    by_line: dict[int, list[str]] = {}
    # Attach each problem to the entry it falls in.
    starts = [e.line for e in entries]
    for problem in problems:
        try:
            line = int(problem.split(":")[0].removeprefix("line ").strip())
        except ValueError:
            continue
        owner = max((s for s in starts if s <= line), default=None)
        if owner is not None:
            by_line.setdefault(owner, []).append(problem.split(": ", 1)[1])
    rows = []
    for entry in entries:
        ident = f"D-{entry.number:03d}" if entry.number is not None else "?"
        get = entry.fields.get
        issues = by_line.get(entry.line, [])
        status = (
            pill("valid", "ok", "Every required field is there and in order.")
            if not issues
            else pill(f"{len(issues)} issue(s)", "bad", "Something is missing or out of order.")
        )
        detail = "".join(f'<br><span class="bad">{esc(i)}</span>' for i in issues)
        reversible = get("Reversible", (0, ""))[1]
        rows.append(
            f'<tr><td class="nowrap"><strong>{esc(ident)}</strong></td>'
            f'<td class="nowrap">{esc(get("Date", (0, "-"))[1])}</td>'
            f"<td>{esc(get('Decision', (0, '-'))[1])}{detail}</td>"
            f'<td class="nowrap">{esc(get("Owner", (0, "-"))[1])}</td>'
            f"<td>{esc(reversible or '-')}</td><td>{status}</td></tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="6" class="muted">No decision log entries.</td></tr>')
    body = (
        '<p class="intro">A written record of decisions that change how the work runs: what was '
        "decided, why, who owns it, when, and whether it can be undone. New entries go at the "
        "end, and a check flags any entry with a missing field or an id or date out of order.</p>"
        '<div class="frame"><table><thead><tr>'
        + th("Id")
        + th("Date")
        + th("Decision")
        + th("Decided by", "owner")
        + th("Can it be undone?", "reversible")
        + th("Complete?", "check")
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )
    return body, len(entries)


# ------------------------------------------------------------------ the page


def render(
    locks: list[tuple[str, lane_lock.Lock | None]],
    findings: list[privacy_scan.Finding],
    scan_scope: str,
    prs: list[dict],
    approvals: list[dict],
    decisions_text: str,
    now: float,
    mode: str,
    scenario: str = "",
    intro: tuple[str, str] | None = None,
    explainer: tuple[tuple[str, str], ...] = (),
    data_note: str = "",
) -> str:
    """Render the page.

    ``intro`` is (kicker, lead) for the demo's two-line header; ``explainer`` is the
    demo's plain-English (heading, text) parts; ``data_note`` says where the data comes from.
    """
    lanes_html, held = lanes_section(locks, now)
    kicker, lead = intro or (
        "Agent governance starter kit",
        "What the agents on this machine are holding, what the privacy scan blocked, "
        "what is waiting for a human to approve, and what was decided.",
    )
    scan_html = scan_section(findings, scan_scope)
    landing_html, waiting = landing_section(prs, approvals)
    decisions_html, decision_count = decisions_section(decisions_text)
    stamp = dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    tiles = [
        (held, "machines in use", "lanes held"),
        (len(findings), "privacy findings", "scan findings"),
        (waiting, "changes awaiting a person", "PRs awaiting approval"),
        (decision_count, "decisions on record", "decisions logged"),
    ]
    tiles_html = "".join(
        f'<li class="tile"><div class="value">{esc(v)}</div><div class="label">{esc(label)}</div>'
        f'<div class="term">{esc(term)}</div></li>'
        for v, label, term in tiles
    )
    glossary = (
        '<section aria-labelledby="numbers"><h2 id="numbers">What the numbers mean</h2>'
        '<dl class="glossary">'
        "<dt>Machines in use</dt><dd>Machines (lanes) with a live \"in use\" sign. A sign past "
        "its expiry time is shown as stale and not counted.</dd>"
        "<dt>Privacy findings</dt><dd>Places where the privacy check found something sensitive. "
        "Any finding stops the push until it is fixed.</dd>"
        "<dt>Changes awaiting a person</dt><dd>Proposed changes (pull requests) with no recorded "
        "approval from a person yet.</dd>"
        "<dt>Decisions on record</dt><dd>Entries in the decision log, each checked for missing "
        "fields and order.</dd></dl></section>"
    )
    explain_html = (
        '<div class="explain">'
        + "".join(
            f'<div><h2 id="explain-{i}">{esc(head)}</h2><p>{esc(text)}</p></div>'
            for i, (head, text) in enumerate(explainer, 1)
        )
        + "</div>"
        if explainer
        else ""
    )

    def section(num: int, title: str, term: str, kicker: str, body: str) -> str:
        return (
            f'<section aria-labelledby="s{num}"><p class="kicker">{esc(kicker)}</p>'
            f'<h2 id="s{num}"><span class="numeral">{num:02d}</span>{esc(title)}'
            f'<span class="term">{esc(term)}</span></h2>{body}</section>'
        )

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Agent governance dashboard</title>"
        '<meta name="description" content="Who approved this AI change? Guardrails for AI coding '
        'agents, where every rule comes with a tool that enforces it.">'
        f"<style>{CSS}</style></head><body>"
        f'<header aria-labelledby="intro-title"><p class="kicker">{esc(kicker)}</p>'
        '<h1 id="intro-title">Governance dashboard</h1>'
        f'<p class="lede">{esc(lead)}</p>'
        f'<p class="note">{esc(mode)} &middot; generated {esc(stamp)}</p>'
        + (f'<p class="note">{esc(data_note)}</p>' if data_note else "")
        + explain_html
        + (f'<p class="scenario">{esc(scenario)}</p>' if scenario else "")
        + '<hr class="rule"></header><main>'
        f'<ul class="tiles">{tiles_html}</ul>'
        + glossary
        + section(1, "Who is using each machine", "Lane locks", "Lane discipline", lanes_html)
        + section(2, "Privacy check", "Privacy scan", "Privacy by default", scan_html)
        + section(3, "Changes waiting to go in", "Landing queue", "Human-approved landing", landing_html)
        + section(4, "Decision record", "Decision log", "Logged decisions", decisions_html)
        + '</main><footer><hr class="rule">'
        "<p>Built with agent-governance-starter-kit &middot; "
        f'<a href="{SITE_URL}">marlonliemann.com</a></p></footer></body></html>\n'
    )


def render_demo() -> str:
    data = demo_data.build()
    scanner = privacy_scan.Scanner()
    findings = [f for name, body in data["files"].items() for f in scanner.scan_text(name, body)]
    return render(
        data["locks"],
        findings,
        data["scan_scope"],
        data["prs"],
        data["approvals"],
        data["decisions"],
        data["now"],
        "Demo on synthetic data (fixed seed), read-only",
        data["scenario"],
        intro=(demo_data.INTRO_KICKER, demo_data.INTRO_LEAD),
        explainer=demo_data.EXPLAINER,
        data_note=demo_data.SYNTHETIC_NOTE,
    )


def render_live(
    repo: Path, approvals_path: Path | None, decisions_path: Path | None, prs_path: Path | None
) -> str:
    now = time.time()
    directory = lane_lock.lock_dir()
    locks = []
    for path in sorted(directory.glob("*.lock")):
        try:
            locks.append((path.stem, lane_lock.read_lock(directory, path.stem)))
        except lane_lock.LockError:
            continue
    terms_path = privacy_scan.resolve_terms_path(None)
    root = privacy_scan.repo_root(repo)
    scanner = privacy_scan.Scanner(privacy_scan.load_terms(terms_path), privacy_scan.load_allow(root))
    findings = list(privacy_scan.scan_tracked(scanner, root))
    scope = "tracked files" + (" with personal terms" if scanner.terms else ", patterns only")

    def load_json(path: Path | None) -> list[dict]:
        if path is None or not path.is_file():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []

    decisions = ""
    if decisions_path and decisions_path.is_file():
        decisions = decisions_path.read_text(encoding="utf-8")
    return render(
        locks,
        findings,
        scope,
        load_json(prs_path),
        load_json(approvals_path),
        decisions,
        now,
        "Live mode",
    )


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="dashboard", description="Render the governance dashboard.")
    parser.add_argument("--demo", action="store_true", help="render synthetic demo data")
    parser.add_argument("--out", default="governance.html", help="output HTML file")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--approvals", help="approvals JSON (default $GOVKIT_APPROVALS)")
    parser.add_argument("--prs", help="JSON list of open PRs: repo, pr, head, fast_forward, scan_clean")
    parser.add_argument("--decisions", default="docs/decisions.md")
    args = parser.parse_args(argv)

    if args.demo:
        page = render_demo()
    else:
        approvals = args.approvals or os.environ.get("GOVKIT_APPROVALS")
        try:
            page = render_live(
                Path(args.repo),
                Path(approvals).expanduser() if approvals else None,
                Path(args.decisions),
                Path(args.prs) if args.prs else None,
            )
        except Exception as exc:  # report, don't trace back with paths
            print(f"dashboard: could not read live state ({exc.__class__.__name__})", file=out)
            return 2
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    # open(newline=) rather than write_text(newline=), which needs Python 3.10+.
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    print(f"dashboard written: {target.as_posix()}", file=out)
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
