# Building a master and capturing the config

Read when the package has no master file, or when its master can't simply
`include` the template config. Human version:
[LDI 96-01 Using config.do](https://labordynamicsinstitute.github.io/ldilab-manual/96-01-using-config-stata.html)
(R: 96-11, MATLAB: 96-21).

## No master: build one

The absence is a finding. Check whether a `[SUGGESTED]`/`[REQUIRED]`
main-control-file tag exists from a prior round. Keep your scaffolding separate
from the authors' code so the diff stays honest about what you changed.

**`config.do`**: copy the repo's `template-config.do` into the package folder
and use scenario `B`, so `${rootdir}` is the package folder you launched from
(scenario `A` steps up one directory, which only works when Stata starts in a
code subdirectory). Declare every third-party dependency in its
`ssc_packages` local as failures surface.

**`master.do`** in the package folder, calling every program in the order the
README (or the file numbering) gives. The shape, not the specifics:

```stata
include "config.do"
* adapt to what the programs expect, for example:
*   global root "${rootdir}"          // a root global the authors set by hand
*   cap mkdir "${rootdir}/output"     // an output directory they assume exists
*   cd "${rootdir}/code"              // if relative paths assume the code folder

do "${rootdir}/<path>/<first program>.do"
do "${rootdir}/<path>/<second program>.do"
...
di as result "===== END MASTER ====="
```

Include programs that ship misfiled (e.g. an appendix program at the deposit
root), since running them is the point, but record the misfiling as a finding.

## Authors' master in a subdirectory

Launch from the package folder anyway and call it by path
(`stata19 -b do code/main.do`), with `include "config.do"` added at its top;
`include` resolves against the working directory, which is still the package
folder.

## Master can't `include` the config

When the master is not in the config's language, or starts a fresh process per
program (SCons, Make, Snakemake, shell), any mechanism that captures the same
information (logs, system info, package-local library path, declared
dependencies) is acceptable. For Stata, a `profile.do` that runs `config.do`
is sanctioned by LDI 96-01 ("replace `main.do` with `profile.do`"). If the
build tool needs a different executable name or path, use a mechanism the
authors support (environment variable, their config file) before editing code.

Choose the least invasive option; prefer one that leaves the authors' files
untouched over adding an `include` to every program. Record the mechanism in
`## Replication steps`, among the convenience edits.
