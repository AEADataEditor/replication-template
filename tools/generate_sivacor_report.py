#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

"""
Generate a standalone SIVACOR mini-report (a single Markdown file).

Fills template/SIVACOR_report.md with the SIVACOR snippets in generated/
(written by generate_sivacor_partb.sh / 18_summarize_sivacor.sh; this script
does not create them), and with the manuscript number and title taken from the
title line of REPLICATION-PartA.md, or else REPLICATION.md. The "trusted
verification system" checkbox that the snippets repeat is dropped, since the
mini-report states it once at the top.

Usage:
    generate_sivacor_report.py [--indir generated] [--template template/SIVACOR_report.md]
                               [--report REPLICATION.md] [--output generated/SIVACOR-report.md]
"""

import argparse
import os
import re
import sys
from datetime import date

from replace_placeholders import fill_template

TITLE_PLACEHOLDER = "# [MC number] [Manuscript Title]"
DATE_PLACEHOLDER = "[Report Date]"
VERIFICATION_BOX = "- [x] The reproducibility check was conducted by a trusted verification system"
REQUIRED_SNIPPET = "sivacor-partb-findings.md"
OPTIONAL_SNIPPETS = (
    "sivacor-partb-computing-environment.md",
    "sivacor-partb-replication-steps.md",
    "sivacor-partb-appendix.md",
)
REPORT_CANDIDATES = ("REPLICATION-PartA.md", "REPLICATION.md")


def parse_title(text):
    """Return (mc, title) from the first H1 of a report. The template convention is
    "# [MC number] [Manuscript Title] Validation and Replication results".
    Returns ("", "") when the title is missing or still the template placeholder."""
    line = next((l for l in text.splitlines() if l.startswith("# ")), "")[2:].strip()
    m = re.fullmatch(r"\[([^\]]*)\]\s*\[(.*)\]\s*(.*)", line)
    if m:
        mc, title = m.group(1).strip(), (m.group(2) + " " + m.group(3)).strip()
    else:
        mc, title = "", line
    title = re.sub(r"\s*Validation and Replication results\s*$", "", title).strip()
    if not title or mc == "MC number" or title == "Manuscript Title":
        return "", ""
    return mc, title


def heading(mc, title):
    if not title:
        return TITLE_PLACEHOLDER
    return f"# {mc}: {title}" if mc else f"# {title}"


def build_report(template, indir, mc, title, today=None):
    text = fill_template(template, indir)
    text = text.replace(TITLE_PLACEHOLDER, heading(mc, title), 1)
    text = text.replace(DATE_PLACEHOLDER, (today or date.today()).strftime("%B %d, %Y"))
    return "\n".join(line for line in text.split("\n") if not line.startswith(VERIFICATION_BOX))


def find_report(report):
    if report:
        return report if os.path.isfile(report) else None
    return next((c for c in REPORT_CANDIDATES if os.path.isfile(c)), None)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a standalone SIVACOR mini-report.")
    parser.add_argument("--indir", default="generated", help="Directory holding the sivacor-partb-*.md snippets")
    parser.add_argument("--template", default="template/SIVACOR_report.md", help="Mini-report template")
    parser.add_argument("--report", default="", help="Report to take the title from (default: REPLICATION-PartA.md, else REPLICATION.md)")
    parser.add_argument("--output", default="", help="Output file (default: <indir>/SIVACOR-report.md)")
    args = parser.parse_args(argv)

    output = args.output or os.path.join(args.indir, "SIVACOR-report.md")

    if not os.path.isfile(args.template):
        print(f"ERROR: Template file '{args.template}' not found.")
        return 1
    findings = os.path.join(args.indir, REQUIRED_SNIPPET)
    if not os.path.isfile(findings) or os.path.getsize(findings) == 0:
        print(f"ERROR: {findings} not found or empty. Run ./automations/18_summarize_sivacor.sh first.")
        return 1
    for name in OPTIONAL_SNIPPETS:
        path = os.path.join(args.indir, name)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            print(f"WARNING: {path} not found or empty.")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Not available.\n")

    report = find_report(args.report)
    if report is None:
        print("ERROR: Could not find a report (REPLICATION-PartA.md or REPLICATION.md) to take the title from.")
        return 1
    with open(report, encoding="utf-8") as f:
        mc, title = parse_title(f.read())
    if not title:
        print(f"WARNING: no manuscript title filled in in {report}; the template placeholders are kept.")

    with open(args.template, encoding="utf-8") as f:
        template = f.read()
    with open(output, "w", encoding="utf-8") as f:
        f.write(build_report(template, args.indir, mc, title))
    print(f"Wrote {output} ({heading(mc, title)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
