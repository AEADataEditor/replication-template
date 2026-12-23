---
name: aea-sivacor-prepare
description: Use when an aearep-NNNN replication package is to be run ON SIVACOR (submit.sivacor.org) rather than by us — preparing the deposit as a ZIP for upload, adding a main file, and writing the SIVACOR workflow file. Triggers on "prepare this for SIVACOR", "run this on SIVACOR", "make a SIVACOR ZIP", "upload to SIVACOR", "get a TRO for this package", or any request that combines SIVACOR with running or preparing a package, even if it also names aea-replication-run. SIVACOR is a remote service that does the run; this skill only prepares and inspects files, and never runs the code locally. Not for a package that already comes back with a `tro/` directory (the pipeline reports on that), nor for only inviting authors to use SIVACOR (sample-language-report.md).
---

# Preparing an AEA replication package for SIVACOR

SIVACOR is a **service**. A person uploads a ZIP at <https://submit.sivacor.org>,
SIVACOR runs it unattended and returns a signed package. **SIVACOR does the
run; you prepare the upload.** What you deliver is a ZIP file, a workflow file,
and a short list of what you added or changed.

## Do not run the package

- Don't run the authors' code, in a container or natively, unless the user
  explicitly asks for a local run.
- The SIVACOR documentation names the public container images it uses. They are
  there so you can fill in the workflow file. They are not an invitation to pull an image and
  test in it: that is not a test of SIVACOR, and it can use up time, disk
  space and software licenses nobody asked you to use.
- Inspect the files instead (step 4). If only a run could settle a question,
  say so and leave it to SIVACOR, or ask.

`aea-replication-run` is for runs **we** do. From it, use only the parts about
orientation, the package's conventions, and the main file and config
([master-and-config.md](../aea-replication-run/references/master-and-config.md)).
Skip its environment, container, iteration and verification sections.

## 1. Read the current SIVACOR instructions

SIVACOR publishes its own skill and updates it regularly. It is the authority on
images, limits, how the main file is started, dependencies, and the workflow file
format. Fetch it each time; don't rely on memory. This file deliberately does not
repeat those rules, and they must not be copied into it:

```bash
curl -fsSL https://docs.sivacor.org/SKILL.md -o <scratch-dir>/sivacor-SKILL.md
```

Read all of it (it is long; a truncated preview is not enough). Then read the
images page it links to: not just the list of tags, but the whole entry for the
software you will use, including its notes. Requirements for one software may
appear only there, and they override the general advice in the skill. If either
page can't be fetched, stop and tell the user rather than guessing.

It is written for authors submitting their own package. Where it differs from
this file on what *we* do (who runs, who uploads, what we may change), this
file wins.

## 2. Check that the package can go to SIVACOR

Resolve the package folder with `. ./tools/resolve_project_id.sh`, then read the
README and the code. Stop and ask the user before building anything if:

- **Data may not be uploaded to a third party.** This covers anything in
  `restricted/`, anything obtained privately
  (`python3 tools/jira_get_info.py <TICKET> dcaf_private`), and anything whose
  terms forbid it. Excluding a file from the *published* package is not the same
  as not uploading it.
- **SIVACOR's skill rules it out**: software that isn't offered, or a package
  over the size or resource limits.

Also compare the folder with `generated/manifest.txt`: `data/` and many data
formats are gitignored, so a fresh clone may lack files the code needs.

## 3. Add what is missing, and nothing else

- **Main file.** Use the authors' own if there is one. Otherwise write a small
  one in the package folder that calls their programs unmodified, in README
  order, and stops at the first error. Follow SIVACOR's rules for its name.
- **Config.** Include the template config for the language, as in
  `aea-replication-run`.
- **Saved output.** SIVACOR has no screen. If a program only displays a figure
  or table, have your main file save it, where that is possible without
  changing the authors' code.
- **Dependencies.** Handle them the way SIVACOR's skill describes for the
  language.

Say in a comment at the top of each file you add that it is not part of the
authors' deposit. Edit the authors' files only when the code can't run
otherwise (a hard-coded path, for instance), and list each edit. Ask first
before any larger change.

## 4. Inspect, then build the ZIP

Check by reading and searching, not by running. Go through the pre-submission
checks in SIVACOR's skill, and also confirm:

- every input file the code opens is there, and every output directory is
  either there or created by the code;
- no credentials, license files, logs or leftovers from earlier runs.

Zip the **contents** of the package folder, so that the README is at the top
level. Write the ZIP to the repository root, not into the package folder:

```bash
rm -f "${projectID}-sivacor.zip"
(cd "$projectID" && zip -r -X "../${projectID}-sivacor.zip" .)
unzip -l "${projectID}-sivacor.zip"
```

Confirm from the ZIP itself that the main file is there exactly once, nothing
restricted is included, and the authors' files are unchanged except for the
edits you list. `*.zip` is gitignored; leave the ZIP uncommitted.

## 5. Write the workflow file

Write `sivacor-workflow.yml` in the repository root, next to the ZIP and not
inside it, so the user can import it on the submission form. Take the format from
SIVACOR's skill. Set network isolation for each step as SIVACOR's skill and the
images page say for that software.

Match the software version in the README. If it states none, use the newest one
on the list and note the missing version as a finding. Never put real secrets
in this file.

## 6. Hand over to the user

The user uploads and submits. Don't log in, upload or submit yourself. Report:

- the full paths of the ZIP and the workflow file;
- which files you added, and any edits to the authors' files;
- problems you noticed while reading the code, marked as **not yet confirmed
  by a run**;
- that the code has **not been run**. Never write "tested" or "works".

**Leave `REPLICATION-PartB.md` alone.** Once the deposit contains the signed
package (a `tro/` directory), the populate pipeline fills Part B from the signed
record, but only if nobody has edited the file
(`automations/28_sivacor_partb.sh`). Findings and Classification also need
the actual results. Keep your notes in the reply to the user.

## After the SIVACOR run

- **It succeeded**: the user downloads the Replicated Package, or has the
  `9-download-sivacor` pipeline fetch it. That pipeline *replaces* the contents
  of the package folder, on a new `sivacor-<id>` branch, so commit anything
  there that must be kept first.
  Comparing the output with the manuscript is still our job: a signed run shows
  that the code ran, not that the numbers match. Use the "Verify the numbers"
  and "Write it into REPLICATION.md" sections of `aea-replication-run`.
- **It failed**: ask for the run output log and the run error log, fix the
  cause under the rules in step 3, rebuild the ZIP, and hand it over again.
