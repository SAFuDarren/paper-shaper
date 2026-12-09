"""Scan public drafts, staged files and outgoing commits for private content."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from workflow_state import configure_stdio


RULES = {
    "personal home path": re.compile(
        r"(?<![\w.])/(?:Users|home)/(?!you\b|example\b|ubuntu\b)[\w.-]+"
        r"|\b[A-Za-z]:[\\/]+Users[\\/]+(?!you\b|example\b|runneradmin\b)[\w.-]+",
        re.IGNORECASE,
    ),
    "local temporary path": re.compile(
        r"/(?:private/)?var/folders/[\w+-]{2}/|/private[/]tmp/"
        r"|/tmp/[\w.-]+\.[A-Za-z0-9]{8,12}\b"
    ),
    "personal email": re.compile(
        r"\b[\w.%+-]+@(?:gmail|googlemail|outlook|hotmail|live|icloud|me|yahoo|protonmail|proton|qq|163|126)"
        r"\.(?:com|me|net|cn)\b", re.IGNORECASE
    ),
    "private key header": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "credential token": re.compile(
        r"(?<![\w-])(?:sk-[\w-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[\w]{20,})"
    ),
    "URL with credentials": re.compile(
        r"\b(?:https?|postgres(?:ql)?)://[^\s/:'\"<>]+:[^\s/@'\"<>]+@"
    ),
}


PRIVATE_PATH = re.compile(
    r"(?:^|/)(?:\.env(?:\.[^/]+)?|workflow-state\.json|\.workflow\.lock|\.workflow-[^/]+\.json)(?:/|$)"
    r"|(?:^|/)receipts/|^(?:\.agents|\.claude|\.codex)/skills/|^\.(?:codex/config\.toml|claude/settings\.local\.json)$"
    r"|^(?:runs|paper-work|\.paper-work|build|dist)/|\.log$", re.IGNORECASE
)
ATTRIBUTION = re.compile(
    r"^(?:Signed-off-by|Co-authored-by):[ \t]*([^<\r\n]+)<([^>\r\n]+)>",
    re.IGNORECASE | re.MULTILINE,
)


def scan(text, location, terms):
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        for name, pattern in RULES.items():
            if pattern.search(line):
                findings.append(f"{location}:{number}: {name}")
        if any(term in line.casefold() for term in terms):
            findings.append(f"{location}:{number}: private term")
    return findings


def git_bytes(*arguments):
    return subprocess.check_output(["git", *arguments], stderr=subprocess.PIPE)


def index_entries():
    for entry in git_bytes("ls-files", "--stage", "-z").split(b"\0")[:-1]:
        metadata, path = entry.split(b"\t", 1)
        mode, oid, stage = metadata.decode("ascii").split()
        if stage != "0":
            raise ValueError("Resolve conflicts in the Git index before scanning.")
        yield mode, oid, path


def tree_entries(commit):
    for entry in git_bytes("ls-tree", "-r", "-z", commit).split(b"\0")[:-1]:
        metadata, path = entry.split(b"\t", 1)
        mode, _, oid = metadata.decode("ascii").split()
        yield mode, oid, path


def inspect_files(entries, terms, location="indexed", seen=None):
    findings, skipped = [], 0
    for index, entry in enumerate(entries, 1):
        if seen is not None:
            if entry in seen:
                continue
            seen.add(entry)
        mode, oid, raw_path = entry
        path = os.fsdecode(raw_path)
        path_findings = scan(path, f"{location} path {index}", terms)
        if PRIVATE_PATH.search(path):
            path_findings.append(f"{location} path {index}: local-only tracked path")
        findings.extend(path_findings)
        label = path if location == "indexed" else f"{location} {path}"
        if path_findings or not path.isprintable():
            label = f"{location} item {index}"
        if mode == "160000":
            skipped += 1
            continue
        content = git_bytes("cat-file", "blob", oid)
        try:
            if b"\0" in content:
                raise UnicodeError
            text = content.decode("utf-8-sig")
        except UnicodeError:
            skipped += 1
            continue
        findings.extend(scan(text, label, terms))
    return findings, skipped


def public_identity(email, *, git_committer=False):
    email = email.strip().casefold()
    return (email.endswith("@users.noreply.github.com")
            or (git_committer and email == "noreply@github.com"))


def inspect_commits(revisions, terms):
    base, delimiter, head = revisions.partition("..")
    if (not delimiter or not base or not head or head.startswith(".")
            or base.startswith("-") or head.startswith("-")):
        raise ValueError("Supply an outgoing commit range as BASE..HEAD.")
    base, head = [git_bytes("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
                  for ref in (base, head)]
    seen_files = set(tree_entries(base))
    findings, skipped = [], 0
    for commit in git_bytes("rev-list", "--reverse", base + ".." + head).decode().splitlines():
        where = "commit " + commit[:12]
        metadata = git_bytes("show", "-s", "--encoding=UTF-8", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", commit)
        author, author_email, committer, committer_email, message = metadata.decode("utf-8").split("\0", 4)
        findings.extend(scan(message, where + " message", terms))
        people = [("author", author, author_email, False), ("committer", committer, committer_email, True)]
        people.extend(("attribution", name, email, False) for name, email in ATTRIBUTION.findall(message))
        for role, name, email, git_committer in people:
            findings.extend(scan(name, f"{where} {role}", terms))
            if not public_identity(email, git_committer=git_committer):
                findings.append(f"{where}: use a public noreply address for {role}")
        changed, skipped_count = inspect_files(tree_entries(commit), terms, where, seen_files)
        findings.extend(changed)
        skipped += skipped_count
    return findings, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", help="UTF-8 drafts or - for standard input")
    parser.add_argument("--tracked", action="store_true", help="scan the Git index")
    parser.add_argument("--commit-range", metavar="BASE..HEAD",
                        help="scan outgoing commit identities, messages and file versions")
    parser.add_argument("--terms-file", type=Path, help="local list of private terms")
    args = parser.parse_args(argv)
    if not (args.files or args.tracked or args.commit_range):
        parser.error("Supply a draft, - for standard input, --tracked, or --commit-range.")

    findings, skipped, terms = [], 0, []
    try:
        if args.terms_file is not None:
            terms = [
                line.strip().casefold()
                for line in args.terms_file.read_text(encoding="utf-8-sig").splitlines()
                if line.strip()
            ]
        for index, name in enumerate(args.files, 1):
            content = sys.stdin.buffer.read() if name == "-" else Path(name).read_bytes()
            findings.extend(scan(content.decode("utf-8-sig"), f"draft {index}", terms))
        if args.tracked:
            indexed_findings, skipped = inspect_files(index_entries(), terms)
            findings.extend(indexed_findings)
        if args.commit_range:
            commit_findings, skipped_count = inspect_commits(args.commit_range, terms)
            findings.extend(commit_findings)
            skipped += skipped_count
    except (OSError, UnicodeError, subprocess.CalledProcessError):
        parser.exit(2, "Could not read a UTF-8 draft, local terms file, or Git records.\n")
    except ValueError as error:
        parser.exit(2, f"{error}\n")

    for finding in findings:
        print(finding)
    if skipped:
        print(f"Skipped {skipped} binary, non-UTF-8, or submodule entry or entries.")
    if findings:
        print(f"Public content check found {len(findings)} item(s) to review.")
        return 1
    print("Public content check passed for the text and paths scanned.")
    return 0


if __name__ == "__main__":
    configure_stdio()
    raise SystemExit(main())
