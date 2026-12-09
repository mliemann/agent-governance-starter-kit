"""Privacy scan: keep personal data and secrets out of a git repository.

Scans the working tree, the staged index or the full git history for:

* built-in pattern classes (emails, IP addresses, home-folder paths, private
  host names, API-key shapes, private keys, phone numbers), and
* personal terms read from a file kept OUTSIDE the repository, and
* with ``--history``: every commit's author and committer email, which must
  be on an exact allowlist (see ``load_identities``).

Findings are printed as ``location  [class]`` only. The matched value and
the personal terms themselves are never printed, so the scan's own output is
safe to paste into a log, an issue or a chat.

Exit codes: 0 clean, 1 findings, 2 usage or configuration error.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

TERMS_ENV = "GOVKIT_TERMS_FILE"
ALLOW_FILE = ".privacy-allow"

# Values that are public by design and safe in any repository.
DEFAULT_ALLOW = (
    "users.noreply.github.com",
    "noreply@github.com",  # GitHub's web-flow committer
    "noreply@anthropic.com",
    "example.com",
    "example.org",
    "example.net",
    "127.0.0.1",
    "0.0.0.0",
)

# Each pattern is a (class, regex) pair. Class names are what gets printed.
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    (
        "ip-address",
        re.compile(r"(?<![\d.])(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\d.])"),
    ),
    (
        "home-path",
        re.compile(
            r"(?i)(?:[A-Z]:[\\/]+Users[\\/]+|/Users/|/home/)"
            r"(?!(?:<|\$|%|\{|USER|USERNAME|YOU|you|name|example|runner)\b)[A-Za-z0-9._-]{2,}"
        ),
    ),
    (
        "private-hostname",
        re.compile(r"(?i)\b[a-z0-9][a-z0-9-]*\.(?:local|lan|home|internal|corp|intranet)\b(?![(.\w-])"),
    ),
    (
        "api-key",
        re.compile(
            r"\b(?:AKIA[0-9A-Z]{16}"
            r"|gh[pousr]_[A-Za-z0-9]{30,}"
            r"|github_pat_[A-Za-z0-9_]{30,}"
            r"|sk-[A-Za-z0-9_-]{20,}"
            r"|xox[abprs]-[A-Za-z0-9-]{10,}"
            r"|AIza[0-9A-Za-z_-]{35})"
        ),
    ),
    ("private-key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("phone", re.compile(r"(?<![\w+])\+\d{1,3}[ .-]?\(?\d{2,4}\)?[ .-]?\d{3,4}[ .-]?\d{3,4}\b")),
)

# Documentation-only IP ranges (RFC 5737) are fine to use in examples.
_DOC_IP = re.compile(r"^(?:192\.0\.2|198\.51\.100|203\.0\.113)\.")


@dataclass(frozen=True)
class Finding:
    location: str
    kind: str

    def __str__(self) -> str:
        return f"{self.location}  [{self.kind}]"


def load_terms(path: Path | None) -> list[str]:
    """Read personal terms, one per line. Blank lines and # comments skipped."""
    if path is None:
        return []
    terms = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        term = raw.strip()
        if term and not term.startswith("#"):
            terms.append(term.lower())
    return terms


def load_allow(repo_root: Path) -> list[str]:
    allow = list(DEFAULT_ALLOW)
    allow_path = repo_root / ALLOW_FILE
    if allow_path.is_file():
        for raw in allow_path.read_text(encoding="utf-8").splitlines():
            item = raw.strip()
            if item and not item.startswith("#"):
                allow.append(item)
    # Longest first, so a long allowed literal is removed before its parts.
    return sorted(set(allow), key=len, reverse=True)


class Scanner:
    def __init__(self, terms: Iterable[str] = (), allow: Iterable[str] = DEFAULT_ALLOW):
        self.terms = [t for t in terms if t]
        # Terms match as whole words (letters and digits on either side break
        # the match), so a short name does not fire inside a longer word.
        # Add variants such as a handle or a joined spelling as their own terms.
        self._term_patterns = [
            re.compile(r"(?<![a-z0-9])" + re.escape(t.lower()) + r"(?![a-z0-9])") for t in self.terms
        ]
        self.allow = [a.lower() for a in allow if a]

    def _strip_allowed(self, line: str) -> str:
        lowered = line.lower()
        for item in self.allow:
            if item in lowered:
                lowered = lowered.replace(item, " ")
        return lowered

    def scan_line(self, line: str) -> list[str]:
        """Return the pattern classes found in one line (no values)."""
        text = self._strip_allowed(line)
        kinds: list[str] = []
        for kind, pattern in PATTERNS:
            # Patterns run on the allow-stripped text; case matters for key
            # shapes, so re-run those on the original where it is unchanged.
            haystack = line if kind in ("api-key", "private-key") else text
            for match in pattern.finditer(haystack):
                value = match.group(0)
                if kind == "ip-address" and _DOC_IP.match(value):
                    continue
                if kind in ("api-key", "private-key") and value.lower() not in text:
                    continue
                kinds.append(kind)
                break
        for term in self._term_patterns:
            if term.search(text):
                kinds.append("personal-term")
                break
        return kinds

    def scan_text(self, label: str, content: str, line_offset: int = 0) -> Iterator[Finding]:
        for number, line in enumerate(content.splitlines(), start=1 + line_offset):
            for kind in self.scan_line(line):
                yield Finding(f"{label}:{number}", kind)


# ---------------------------------------------------------------- git helpers


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("utf-8", errors="replace")


def repo_root(start: Path) -> Path:
    return Path(git(start, "rev-parse", "--show-toplevel").strip())


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def scan_tracked(scanner: Scanner, repo: Path) -> Iterator[Finding]:
    """Scan every tracked file in the working tree."""
    for name in git(repo, "ls-files", "-z").split("\0"):
        if not name:
            continue
        path = repo / name
        if not path.is_file():
            continue
        data = path.read_bytes()
        if _is_binary(data):
            continue
        yield from scanner.scan_text(name, data.decode("utf-8", errors="replace"))


def scan_staged(scanner: Scanner, repo: Path) -> Iterator[Finding]:
    """Scan the staged version of every added, copied, modified or renamed file."""
    names = git(repo, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR")
    for name in names.split("\0"):
        if not name:
            continue
        data = subprocess.run(["git", "show", f":{name}"], cwd=repo, capture_output=True, check=True).stdout
        if _is_binary(data):
            continue
        yield from scanner.scan_text(name, data.decode("utf-8", errors="replace"))


_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def scan_history(scanner: Scanner, repo: Path) -> Iterator[Finding]:
    """Scan every commit message and every added line in all reachable history."""
    try:
        revs = git(repo, "rev-list", "--all").split()
    except subprocess.CalledProcessError:
        return
    for sha in revs:
        short = sha[:9]
        message = git(repo, "log", "-1", "--format=%B", sha)
        yield from scanner.scan_text(f"{short}:message", message)
        patch = git(repo, "show", "--format=", "--unified=0", "--no-color", "--no-ext-diff", sha)
        current = "?"
        line_no = 0
        for line in patch.splitlines():
            if line.startswith("+++ "):
                current = line[6:] if line.startswith("+++ b/") else line[4:]
                continue
            if line.startswith("--- ") or line.startswith("diff --git"):
                continue
            hunk = _HUNK.match(line)
            if hunk:
                line_no = int(hunk.group(1))
                continue
            if line.startswith("+"):
                for kind in scanner.scan_line(line[1:]):
                    yield Finding(f"{short}:{current}:{line_no}", kind)
                line_no += 1


# --------------------------------------------------------- commit identities

IDENTITIES_FILE = ".privacy-identities"
IDENTITIES_ENV = "GOVKIT_IDENTITIES_FILE"
ALLOWED_EMAILS_ENV = "GOVKIT_ALLOWED_EMAILS"


def _read_list(path: Path) -> list[str]:
    items = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        item = raw.strip()
        if item and not item.startswith("#"):
            items.append(item.lower())
    return items


def load_identities(repo: Path, terms_path: Path | None) -> set[str]:
    """Allowed commit emails, compared exactly (case-insensitive).

    Sources, all merged:
    * ``.privacy-identities`` in the repo (placeholders and public service
      addresses such as GitHub's web-flow committer);
    * the file named by ``$GOVKIT_IDENTITIES_FILE``, or ``identities.txt``
      next to the personal terms file (your own no-reply address lives here,
      outside the repo);
    * ``$GOVKIT_ALLOWED_EMAILS``, comma-separated (handy for CI variables).
    """
    allowed: set[str] = set()
    in_repo = repo / IDENTITIES_FILE
    if in_repo.is_file():
        allowed.update(_read_list(in_repo))
    external = os.environ.get(IDENTITIES_ENV)
    candidate = Path(external).expanduser() if external else None
    if candidate is None and terms_path is not None:
        candidate = terms_path.parent / "identities.txt"
    if candidate is not None and candidate.is_file():
        allowed.update(_read_list(candidate))
    for item in os.environ.get(ALLOWED_EMAILS_ENV, "").split(","):
        if item.strip():
            allowed.add(item.strip().lower())
    return allowed


def scan_identities(scanner: Scanner, repo: Path, allowed: set[str]) -> Iterator[Finding]:
    """Every commit's author and committer email must be on the allowlist.

    An allowed email vouches for its commit's name field (for example your
    display name on a merge made with GitHub's web buttons), so the name is
    not checked against personal terms. Any other email is a finding, and
    its name is checked against personal terms too.
    """
    try:
        log = git(repo, "log", "--all", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce")
    except subprocess.CalledProcessError:
        return
    for line in log.splitlines():
        parts = line.split("\0")
        if len(parts) != 5:
            continue
        sha, a_name, a_email, c_name, c_email = parts
        for role, name, email in (("author", a_name, a_email), ("committer", c_name, c_email)):
            if email.strip().lower() in allowed:
                continue
            yield Finding(f"{sha[:9]}:{role}-email", "identity")
            if "personal-term" in scanner.scan_line(name):
                yield Finding(f"{sha[:9]}:{role}-name", "personal-term")


# ------------------------------------------------------------------------ CLI


def resolve_terms_path(arg: str | None) -> Path | None:
    value = arg or os.environ.get(TERMS_ENV)
    return Path(value).expanduser() if value else None


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="privacy_scan", description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="scan staged files only")
    mode.add_argument("--history", action="store_true", help="scan all commits and messages")
    mode.add_argument("--files", nargs="+", metavar="PATH", help="scan these files only")
    parser.add_argument("--repo", default=".", help="repository to scan (default: .)")
    parser.add_argument("--terms-file", help=f"personal terms file (default: ${TERMS_ENV})")
    parser.add_argument("--require-terms", action="store_true", help="fail if no personal terms file is set")
    parser.add_argument(
        "--no-identities",
        action="store_true",
        help="with --history: skip the author/committer email allowlist check",
    )
    args = parser.parse_args(argv)

    terms_path = resolve_terms_path(args.terms_file)
    if terms_path is None and args.require_terms:
        print(f"privacy scan: no terms file. Set ${TERMS_ENV} or pass --terms-file.", file=out)
        return 2
    if terms_path is not None and not terms_path.is_file():
        # The path itself may be personal, so it is not echoed back.
        print("privacy scan: the personal terms file was not found.", file=out)
        return 2

    start = Path(args.repo)
    try:
        root = repo_root(start)
    except (subprocess.CalledProcessError, FileNotFoundError):
        if not args.files:
            print("privacy scan: not inside a git repository.", file=out)
            return 2
        root = start.resolve()

    if terms_path is not None:
        try:
            terms_path.resolve().relative_to(root.resolve())
            print("privacy scan: the terms file must live outside the repository.", file=out)
            return 2
        except ValueError:
            pass

    scanner = Scanner(load_terms(terms_path), load_allow(root))
    if args.staged:
        findings = list(scan_staged(scanner, root))
        scope = "staged files"
    elif args.history:
        findings = list(scan_history(scanner, root))
        scope = "history"
        if not args.no_identities:
            findings.extend(scan_identities(scanner, root, load_identities(root, terms_path)))
            scope = "history and commit identities"
    elif args.files:
        findings = []
        for name in args.files:
            path = Path(name)
            data = path.read_bytes()
            if not _is_binary(data):
                findings.extend(scanner.scan_text(name, data.decode("utf-8", errors="replace")))
        scope = "files"
    else:
        findings = list(scan_tracked(scanner, root))
        scope = "tracked files"

    terms_note = "with personal terms" if scanner.terms else "patterns only, no terms file"
    if findings:
        for finding in findings:
            print(f"  {finding}", file=out)
        print(f"privacy scan FAILED: {len(findings)} finding(s) in {scope} ({terms_note}).", file=out)
        return 1
    print(f"privacy scan clean: {scope} ({terms_note}).", file=out)
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
