"""Scan public drafts and staged UTF-8 content for common private markers."""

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
    "local temporary path": re.compile(r"/(?:private/)?var/folders/[\w+-]{2}/|/private[/]tmp/"),
    "private key header": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "credential token": re.compile(
        r"(?<![\w-])(?:sk-[\w-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[\w]{20,})"
    ),
    "URL with credentials": re.compile(
        r"\b(?:https?|postgres(?:ql)?)://[^\s/:'\"<>]+:[^\s/@'\"<>]+@"
    ),
}


def scan(text, location, terms):
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        for name, pattern in RULES.items():
            if pattern.search(line):
                findings.append(f"{location}:{number}: {name}")
        if any(term in line.casefold() for term in terms):
            findings.append(f"{location}:{number}: private term")
    return findings


def staged_content(terms):
    tracked = subprocess.check_output(
        ["git", "ls-files", "--stage", "-z"], stderr=subprocess.PIPE
    )
    findings, skipped = [], 0
    for index, entry in enumerate(tracked.split(b"\0")[:-1], 1):
        metadata, raw_path = entry.split(b"\t", 1)
        mode, oid, stage = metadata.decode("ascii").split()
        if stage != "0":
            raise ValueError("Resolve conflicts in the Git index before scanning.")
        path = os.fsdecode(raw_path)
        path_findings = scan(path, f"indexed path {index}", terms)
        findings.extend(path_findings)
        location = f"indexed item {index}" if path_findings or not path.isprintable() else path
        if mode == "160000":
            skipped += 1
            continue
        content = subprocess.check_output(
            ["git", "cat-file", "blob", oid], stderr=subprocess.PIPE
        )
        try:
            if b"\0" in content:
                raise UnicodeError
            text = content.decode("utf-8-sig")
        except UnicodeError:
            skipped += 1
            continue
        findings.extend(scan(text, location, terms))
    return findings, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", help="UTF-8 drafts or - for standard input")
    parser.add_argument("--tracked", action="store_true", help="scan the Git index")
    parser.add_argument("--terms-file", type=Path, help="local list of private terms")
    args = parser.parse_args(argv)
    if not args.files and not args.tracked:
        parser.error("Supply a draft, - for standard input, or --tracked.")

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
            indexed_findings, skipped = staged_content(terms)
            findings.extend(indexed_findings)
    except (OSError, UnicodeError, subprocess.CalledProcessError):
        parser.exit(2, "Could not read a UTF-8 draft, local terms file, or the Git index.\n")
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
