# Verifying numbers against the manuscript

Read when comparing output with the paper.

```bash
pdftotext -layout <proof>.pdf proof.txt
grep -nE "TABLE [0-9]+" proof.txt
```

`manuscript_parsed/` (pipeline output) may already have the text and figure
images. Pull each table's output from the log and compare cell by cell. When
delegating a table to a Sonnet sub-agent, give it the manuscript page range,
the log file and program name, and ask for a cell-level list of mismatches,
not a verdict.

## Stata log traps

- Long lines wrap with a `>` continuation, so an exact `grep` for a long
  command silently misses. Flatten before matching.
- Long variable names are abbreviated (`hasba~brank5`); search on the visible
  stem.
- Descriptive tables often aren't printed as such; recompute proportions from
  the cross-tabs the code does print.
- Bootstrap and simulation results reproduce only with `set seed`; its absence
  is a finding.

## Numbers you can't verify (each is a finding)

- **`quiet`-suppressed estimation**: coefficients never reach the log; only
  post-estimation `test`/`lincom` output does.
- **No table export**: grep for
  `esttab|estout|outreg2?|putexcel|export excel|mat2txt|asdoc`. Two such
  commands in 80 programs means nearly every number was meant to be read off a
  console that no longer exists.
- Numbers computed into variables and never displayed: verifiable only by
  re-deriving them, which a replicator shouldn't have to do.

## TRO (SIVACOR) hashes

An unchanged hash is not proof an output was regenerated: the TRO records
content, not write events, so "rewritten byte-for-byte" and "never touched"
look the same. Before writing "regenerated and matches", check the SIVACOR
stdout/stderr capture ("… exported successfully"), the code that writes the
file (`graph export … replace`, `fopen(...,'w')`), or a companion file from
the same program whose hash did change. See also
`docs/tools/repository/96-90-verify_sivacor_tro.md`.

## Gitignored outputs

If an exhibit's output is excluded by `.gitignore` (e.g. a `.txt` table), it
can't be compared from the repo alone. Don't fetch it silently: ask the
editor, then follow `aea-report-finalize`'s
`references/gitignored-files.md`.

## Figures

When a figure is reproduced with differences, say exactly what differs (axis
range, label or arrow placement, or only tick intervals). The finalize skill
uses that to decide whether the figure goes into the optional side-by-side
appendix. For PDF figures in the report, follow
[LDI 11-07](https://labordynamicsinstitute.github.io/ldilab-manual/11-07-workflow-writing-report.html#handling-pdf-figures-properly).
