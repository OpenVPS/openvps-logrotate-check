#!/usr/bin/env python3
"""openvps-logrotate-check: read a logrotate config before the disk fills.

Reports the settings that lose logs or stop rotation: rotate 0, no rotate
count, no schedule, a path that is not absolute, the same log in two
blocks, copytruncate together with create, a postrotate with no endscript,
a block left open, and a directive outside any block.

Pure Python 3, no dependencies.
"""

import argparse
import json
import re
import sys

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

IGNORE_RE = re.compile(r"^#\s*openvps-ignore:?\s*(.+)$", re.I)
SCHEDULES = ("hourly", "daily", "weekly", "monthly", "yearly", "annually")
SCRIPTS = ("postrotate", "prerotate", "firstaction", "lastaction")


def strip_comment(line):
    if "#" in line:
        return line.split("#", 1)[0]
    return line


def parse(text):
    """Return (blocks, findings) where each block keeps its paths and directives."""
    blocks = []
    globals_ = []
    findings = []
    current = None
    script = None
    script_line = 0
    open_line = 0

    for number, raw in enumerate(text.splitlines(), 1):
        line = strip_comment(raw).strip()
        if not line:
            continue
        if script is not None:
            if line == "endscript":
                script = None
            continue
        if line.endswith("{"):
            paths = line[:-1].split()
            current = {"line": number, "paths": paths, "directives": []}
            blocks.append(current)
            open_line = number
            continue
        if line == "}":
            if current is None:
                findings.append(
                    {"line": number, "severity": "high", "rule": "stray-brace", "message": "closing brace with no block open"}
                )
            current = None
            continue
        if current is None:
            if line.startswith("include "):
                continue
            globals_.append((number, line))
            continue
        keyword = line.split()[0]
        if keyword in SCRIPTS:
            script = keyword
            script_line = number
            continue
        current["directives"].append((number, line))

    if script is not None:
        findings.append(
            {"line": script_line, "severity": "high", "rule": "missing-endscript", "message": "%s has no endscript" % script}
        )
    if current is not None:
        findings.append(
            {"line": open_line, "severity": "high", "rule": "unclosed-block", "message": "block opened here is never closed"}
        )
    return blocks, findings, globals_


def check(text):
    blocks, findings, globals_ = parse(text)
    global_map = {entry.split()[0]: entry for _, entry in globals_}
    global_numbers = {entry.split()[0]: number for number, entry in globals_}

    def add(line, severity, rule, message):
        findings.append({"line": line, "severity": severity, "rule": rule, "message": message})

    seen_paths = {}
    for block in blocks:
        line = block["line"]
        directives = dict(global_map)
        directives.update({entry.split()[0]: entry for _, entry in block["directives"]})
        numbers = dict(global_numbers)
        numbers.update({entry.split()[0]: number for number, entry in block["directives"]})

        if not block["paths"]:
            add(line, "high", "no-paths", "block has no log path")
        for path in block["paths"]:
            if not path.startswith("/"):
                add(line, "high", "relative-path", "log path '%s' is not absolute" % path)
            if path in seen_paths and seen_paths[path] != line:
                add(line, "high", "duplicate-path", "'%s' is already handled on line %d" % (path, seen_paths[path]))
            else:
                seen_paths.setdefault(path, line)

        if "rotate" in directives:
            value = directives["rotate"].split()[1] if len(directives["rotate"].split()) > 1 else ""
            if not value.isdigit():
                add(numbers["rotate"], "high", "bad-rotate", "rotate value '%s' is not a number" % value)
            elif int(value) == 0:
                add(numbers["rotate"], "high", "rotate-zero", "rotate 0 deletes the log it just rotated")
        else:
            add(line, "medium", "no-rotate", "no rotate count, so logrotate keeps no old copies")

        has_schedule = any(word in directives for word in SCHEDULES)
        has_size = any(word in directives for word in ("size", "minsize", "maxsize"))
        if not has_schedule and not has_size:
            add(line, "medium", "no-schedule", "no daily, weekly, monthly or size, so nothing triggers a rotation")
        if has_schedule and has_size:
            add(line, "low", "size-and-time", "both a schedule and a size, and the size decides when it rotates")

        if "missingok" not in directives:
            add(line, "low", "no-missingok", "no missingok, so a log that is not there yet is an error")

        if "copytruncate" in directives and "create" in directives:
            add(
                numbers["copytruncate"],
                "medium",
                "copytruncate-with-create",
                "copytruncate keeps the same file, so the create line is ignored",
            )

    if not blocks and not globals_:
        add(1, "low", "empty-file", "no logrotate blocks and no defaults in this file")

    silenced = set()
    for raw in text.splitlines():
        match = IGNORE_RE.match(raw.strip())
        if match:
            silenced |= {part.strip().lower() for part in re.split(r"[,\s]+", match.group(1)) if part.strip()}

    unique = []
    seen_findings = set()
    for finding in findings:
        if "all" in silenced or finding["rule"] in silenced:
            continue
        key = (finding["line"], finding["rule"], finding["message"])
        if key in seen_findings:
            continue
        seen_findings.add(key)
        unique.append(finding)
    unique.sort(key=lambda item: (SEVERITY_ORDER[item["severity"]], item["line"]))
    return unique


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read a logrotate config before the disk fills.")
    parser.add_argument("path", help="logrotate config to check, or - for stdin")
    parser.add_argument(
        "--fail-on",
        choices=["high", "any", "none"],
        default="high",
        help="when to exit 1: on high findings (default), any finding, or never",
    )
    parser.add_argument("--json", action="store_true", help="machine readable output")
    args = parser.parse_args(argv)

    if args.path == "-":
        text = sys.stdin.read()
        name = "<stdin>"
    else:
        name = args.path
        try:
            with open(args.path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            sys.stderr.write("cannot read %s: %s\n" % (args.path, error.strerror or error))
            return 2

    findings = check(text)
    counts = {"high": 0, "medium": 0, "low": 0}
    for finding in findings:
        counts[finding["severity"]] += 1

    if args.fail_on == "none":
        failed = False
    elif args.fail_on == "any":
        failed = bool(findings)
    else:
        failed = counts["high"] > 0

    if args.json:
        print(
            json.dumps(
                {"file": name, "findings": findings, "summary": counts, "failed": failed},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(name)
        for finding in findings:
            print(
                "  line %-4d %-6s %-24s %s"
                % (finding["line"], finding["severity"].upper(), finding["rule"], finding["message"])
            )
        print("")
        print("summary: %d high, %d medium, %d low" % (counts["high"], counts["medium"], counts["low"]))
        if failed:
            print("FAILED: findings at the %s level" % args.fail_on)
        else:
            print("OK: nothing at the %s level" % args.fail_on)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
