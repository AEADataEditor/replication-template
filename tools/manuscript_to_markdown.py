#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Lars Vilhuber and contributors.
# Author(s): Lars Vilhuber
# Licensed under the BSD 3-Clause License; see the LICENSE file at the repository root.

"""
Convert the manuscript PDF(s) in a directory to Markdown, with the figures
extracted as images. The conversion is mechanical: nothing is interpreted,
summarized or corrected.

Usage:
    manuscript_to_markdown.py [--source-dir DIR] [--output-dir DIR]
                              [--engine auto|marker|markitdown] [--list]
                              [--note-file FILE]
    manuscript_to_markdown.py [--source-dir DIR] [--checksum-file FILE]
                              --needs-conversion | --record-checksums
    manuscript_to_markdown.py -h|--help

A file counts as the manuscript when its name is
    - PDF_Proof.PDF (any case), or
    - a journal acronym followed by the manuscript number, e.g.
      AEJApp-2025-0453.R1_Proof_hi.pdf or AER-2025-0473_AO.pdf
Other PDFs (forms, "Data and Code Availability.pdf", 13071-2.pdf) are ignored,
including data and code availability forms named after the manuscript, such as
AEJPol-2025-0139_da.pdf or JEL-2026-1824-DCAF.pdf.

Options:
    --source-dir DIR   Directory with the PDFs (default: current directory)
    --output-dir DIR   Directory for the results (default: manuscript_parsed).
                       Each manuscript gets <output-dir>/<file stem>/, holding
                       <file stem>.md and the extracted images.
    --engine           marker:     marker_single, OCR disabled (layout, tables,
                                   equations and figures as images)
                       markitdown: text only, no images; fast
                       auto:       marker, then markitdown if marker is missing
                                   or fails (default)
    --list             Print the files that would be converted and stop
    --note-file FILE   Write what the reader of the result should know to FILE:
                       manuscripts converted without figures because marker
                       failed, and manuscripts that could not be converted.
                       Empty if there is nothing to report.
    --checksum-file FILE
                       SHA-256 checksums of the manuscripts last converted, in
                       sha256sum format (default: generated/manuscript.sha256)
    --needs-conversion Compare the manuscripts with the checksum file and stop.
                       Exit code 0 if they need converting: the file is missing
                       or empty, or a manuscript was changed, renamed, added or
                       removed. Exit code 3 if they are unchanged or there are
                       none.
    --record-checksums Write the checksums of the manuscripts to the checksum
                       file and stop. Writes nothing if there are none.

Exit code: 0 on success or when no manuscript is found, 1 if a manuscript could
not be converted by any engine or is not a PDF. See --needs-conversion for its exit codes.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

MANUSCRIPT_PATTERNS = (
    re.compile(r"^PDF_Proof.*\.pdf$", re.IGNORECASE),
    re.compile(r"^[A-Za-z]+-\d{4}-\d+.*\.pdf$"),
)
# Data and code availability forms: "da" or "dcaf" as a whole part of the name
FORM_PATTERN = re.compile(r"[_-](da|dcaf)[ ._-]", re.IGNORECASE)
ENGINES = ("marker", "markitdown")
DEFAULT_CHECKSUM_FILE = os.path.join("generated", "manuscript.sha256")
EXIT_NO_CONVERSION = 3


def find_manuscripts(directory):
    """Sorted names of the manuscript PDFs directly in directory."""
    names = []
    for name in sorted(os.listdir(directory)):
        if FORM_PATTERN.search(name):
            continue
        if os.path.isfile(os.path.join(directory, name)) and any(p.match(name) for p in MANUSCRIPT_PATTERNS):
            names.append(name)
    return names


def is_pdf(path):
    """True if the file has a PDF header (which readers accept within the first 1024 bytes)."""
    with open(path, "rb") as f:
        return b"%PDF-" in f.read(1024)


def manuscript_checksums(directory, names):
    """The checksums of the named files in directory, in sha256sum format."""
    lines = []
    for name in names:
        digest = hashlib.sha256()
        with open(os.path.join(directory, name), "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        lines.append(f"{digest.hexdigest()}  {name}\n")
    return "".join(lines)


def needs_conversion(directory, names, checksum_file):
    """Return (True if the manuscripts differ from checksum_file, the reason)."""
    if not names:
        return False, f"No manuscript PDF found in {directory}"
    if not os.path.isfile(checksum_file) or os.path.getsize(checksum_file) == 0:
        return True, f"No checksum recorded in {checksum_file}"
    with open(checksum_file) as f:
        recorded = f.read()
    if recorded == manuscript_checksums(directory, names):
        return False, f"Manuscript unchanged, as recorded in {checksum_file}"
    return True, f"Manuscript differs from {checksum_file}"


def run_marker(pdf, out_dir):
    """Convert with marker_single; its result lands in out_dir/<stem>/."""
    exe = shutil.which("marker_single")
    if not exe:
        raise RuntimeError("marker_single not found")
    subprocess.run([exe, pdf, "--output_dir", out_dir, "--disable_ocr", "--disable_tqdm"], check=True)


def run_markitdown(pdf, out_dir):
    """Convert with markitdown; its result lands in out_dir/<stem>/<stem>.md."""
    exe = shutil.which("markitdown")
    if not exe:
        raise RuntimeError("markitdown not found")
    stem = os.path.splitext(os.path.basename(pdf))[0]
    target = os.path.join(out_dir, stem)
    os.makedirs(target, exist_ok=True)
    subprocess.run([exe, pdf, "-o", os.path.join(target, stem + ".md")], check=True)


RUNNERS = {"marker": run_marker, "markitdown": run_markitdown}


def engine_order(engine):
    return ENGINES if engine == "auto" else (engine,)


def convert(pdf, output_dir, engine="auto", runners=None):
    """Convert one PDF into output_dir/<stem>/. Returns the engine used.

    The engine works in a scratch directory first, so a failed attempt never
    leaves a half-written result behind. Raises RuntimeError if all engines fail.
    """
    runners = runners or RUNNERS
    stem = os.path.splitext(os.path.basename(pdf))[0]
    errors = []
    for name in engine_order(engine):
        with tempfile.TemporaryDirectory() as scratch:
            try:
                runners[name](pdf, scratch)
                produced = os.path.join(scratch, stem)
                if not os.path.isfile(os.path.join(produced, stem + ".md")):
                    raise RuntimeError(f"no {stem}.md produced")
            except (RuntimeError, subprocess.CalledProcessError, OSError) as e:
                errors.append(f"{name}: {e}")
                print(f"{name} failed for {os.path.basename(pdf)}: {e}", file=sys.stderr)
                continue
            target = os.path.join(output_dir, stem)
            shutil.rmtree(target, ignore_errors=True)
            os.makedirs(output_dir, exist_ok=True)
            shutil.move(produced, target)
            return name
    raise RuntimeError("; ".join(errors))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source-dir", default=".")
    p.add_argument("--output-dir", default="manuscript_parsed")
    p.add_argument("--engine", choices=("auto",) + ENGINES, default="auto")
    p.add_argument("--list", action="store_true")
    p.add_argument("--note-file")
    p.add_argument("--checksum-file", default=DEFAULT_CHECKSUM_FILE)
    p.add_argument("--needs-conversion", action="store_true")
    p.add_argument("--record-checksums", action="store_true")
    args = p.parse_args(argv)

    manuscripts = find_manuscripts(args.source_dir)
    if args.needs_conversion:
        needed, reason = needs_conversion(args.source_dir, manuscripts, args.checksum_file)
        print(reason)
        return 0 if needed else EXIT_NO_CONVERSION
    if args.record_checksums:
        if manuscripts:
            os.makedirs(os.path.dirname(args.checksum_file) or ".", exist_ok=True)
            with open(args.checksum_file, "w") as f:
                f.write(manuscript_checksums(args.source_dir, manuscripts))
        return 0
    if args.list:
        print("\n".join(manuscripts) or f"No manuscript PDF found in {args.source_dir}")
        return 0

    if not manuscripts:
        print(f"No manuscript PDF found in {args.source_dir}")
    notes = []

    failed = 0
    for name in manuscripts:
        pdf = os.path.join(args.source_dir, name)
        try:
            # markitdown "converts" any file, so a corrupt one would pass as a success
            if not is_pdf(pdf):
                raise RuntimeError("not a valid PDF file")
            used = convert(pdf, args.output_dir, args.engine)
            print(f"Converted {name} with {used} -> {os.path.join(args.output_dir, os.path.splitext(name)[0])}")
            if used != engine_order(args.engine)[0]:
                notes.append(f"{name} was converted to text only, with no figures, because marker failed (see the build log).")
        except RuntimeError as e:
            failed += 1
            notes.append(f"{name} could not be converted: {e}.")
            print(f"Error: could not convert {name}: {e}", file=sys.stderr)
    if args.note_file:
        with open(args.note_file, "w") as f:
            f.write(" ".join(notes))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
