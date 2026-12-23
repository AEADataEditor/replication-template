# Where and how to run: computing environments

Read before the first run of any package, and whenever the package is not
plain Stata. Human version: [LDI 95 Access to computers](https://labordynamicsinstitute.github.io/ldilab-manual/95_Access_to_computers.html),
[95-10 Windows remote](https://labordynamicsinstitute.github.io/ldilab-manual/95-10-windows-remote.html),
[95-15 Linux remote](https://labordynamicsinstitute.github.io/ldilab-manual/95-15-linux-remote.html),
[ECCO notes](https://labordynamicsinstitute.github.io/ecco-notes/docs/biohpc/slurm-quick-start.html).

## Assess before running, and give the editor options

Before the first run, answer these from the README, the code and Jira, and
present the result to the editor as options (with a recommendation) rather
than just starting:

- **Languages and versions** the README states (Stata, R, MATLAB, Python,
  Julia, ...), and whether the master is a shell script, Makefile, etc.
- **Stated memory and runtime**, per script if given. Compare them against the
  environment, not against whatever machine the agent happens to be on.
- **Restricted data**: is it in the deposit, privately provided
  (`tools/jira_get_info.py <TICKET> dcaf_private`), or simply unavailable? Code
  that needs unavailable data can't be run anywhere; say so instead of
  choosing a bigger machine for it.
- **Data present locally**: `data/` folders are usually gitignored (`.gitignore`
  has `**/data/*`), so a fresh clone may not have them. Compare against
  `generated/manifest.txt` before concluding the deposit lacks data.
- **What the authors' master covers**, and which exhibits need manual edits
  (constants to change and re-run). Both are findings.
- **Staging**: when a full pass takes hours, offer a staged plan: the quick
  scripts first (check them against the paper), then the long ones, then one
  final end-to-end run of the authors' own master.

## The standard environments

Replication runs belong on a managed server, **never on a personal laptop**:
laptop memory is limited, the lab's software licenses and data agreements
don't extend to them, and other team members can't pick the run up. The two
general-purpose environments are:

| | CCSS Cloud | BioHPC (ECCO, `cbsu*`) |
|---|---|---|
| OS | Windows (remote desktop) | Linux (SSH), Slurm scheduler |
| Software | Stata, R, MATLAB, Python installed natively, GUI | `module load` (Stata via `use.own`, R, MATLAB); Apptainer on compute nodes |
| Fits | GUI-only software, Windows-only code (`.exe`, Excel/COM, Windows paths that would need many edits), ArcGIS, Dynare | Long or memory-heavy runs (nodes have 256 GB+), shell/Make masters, containers, anything Linux-native |
| Long runs | Disconnect, never sign out | `sbatch` job (or `tmux` inside an interactive `srun`) |

Other environments (CodeOcean, Codespaces, author-provided servers) are used
when the ticket says so. SIVACOR is not an environment we run code in but a
service that runs an uploaded ZIP: use the `aea-sivacor-prepare` skill. If the
README's memory requirement exceeds what the environment offers, say so before
starting, not after an OOM kill.

### CCSS Cloud (Windows)

- Keep the repository clone on `L:` (the lab share). `D:` is fast but gets
  wiped; anything on `C:` (Documents, Desktop, Downloads) may be deleted at
  any time.
- While code runs, **disconnect** (close the tab/client); signing out kills
  the job. When nothing is running, sign out to free resources. A last line
  `shutdown -l` (via `shell`, `system()`, `os.system()`) signs out when a job
  ends.
- `git commit` and `git push` before every logout.
- Docker is generally not available: use the natively installed software,
  with a package-local library/venv as below. A Unix shell master (`.sh`,
  `make`) needs Git Bash; if that is not enough, run the package on BioHPC
  instead of translating the master.

### BioHPC (Linux, Slurm)

Read [biohpc-slurm.md](biohpc-slurm.md) for the details. In short:

- Clone into the lab workspace (`/home2/ecco_lv39/Workspace`), not `$HOME`.
- Never run code on the login node; it has neither Stata nor Apptainer, so
  don't conclude from it that software is missing.
- Start from `tools/sbatch-shell.sh`. **The agent writes the job script; the
  user submits it** (`sbatch`). Never call `sbatch`, `srun` or `salloc`.
- No Docker inside Slurm jobs (`docker1` is for interactive use on a reserved
  server only). For a container, use Apptainer on the compute node, e.g.
  `apptainer exec docker://python:3.8.5 bash aea-run.sh` (it runs as you, so
  the container uid/permission problems of Docker don't arise).
- Get memory and runtime afterwards from
  `sacct -j JOBID --format=JobID,State,Elapsed,MaxRSS,ExitCode`.

## Getting the software versions right (any language)

The user-wide rule applies everywhere: never use a system-wide interpreter or
library. Match the README's versions as closely as the environment allows,
and record what was actually used.

- **Stata**: the `stata*` container wrappers (where Docker is available, see
  [stata-container.md](stata-container.md)), the native install on CCSS, or
  `module load stata/18` on BioHPC. `template-config.do` gives the
  package-local ado path.
- **R**: `template-main.R` (package-local library). Use the closest available R
  version (`module avail R` on BioHPC; a `rocker/r-ver:<version>` image under
  Apptainer/Docker for an exact match). See LDI 96-10–96-16.
- **MATLAB**: `template-config.m`; `module load matlab/<release>` on BioHPC.
- **Python**: a dedicated environment for the package, never the base install:
  a container from the official `python:<version>` image (exact interpreter),
  or a `uv`/`conda` environment with the stated interpreter version. Install
  the README's pinned versions into it, then save `pip freeze` into the log.
  Put the requirements file and any Dockerfile you write next to the package's
  code, and say in Replication steps that you added them.

Typical undeclared Python dependencies, each a Missing Requirement finding:
`jinja2` (pandas `to_latex`/`Styler`), `openpyxl`/`xlrd` (Excel input),
`kaleido` plus a Chrome browser (plotly `write_image`; `plotly_get_chrome`
installs one), `pyarrow` (parquet). Old official images (e.g. `python:3.8.x`,
Debian buster) need `archive.debian.org` in `sources.list` before `apt-get`
works.

## Logging and the end-of-run check (non-Stata)

When the master is a shell script or a set of scripts, wrap it in a small
driver rather than editing it: the driver records system info and package
versions, runs the authors' master unchanged, `tee`s everything to
`logs/<name>-<timestamp>.log`, times each step, and echoes
`===== END MASTER =====` at the end. Judge the run from the log (sentinel,
`Traceback`, `Error`), not the exit code. For peak memory, use `sacct` under
Slurm, `/usr/bin/time -v`, or the container's `/sys/fs/cgroup/memory.peak`.

Before a run overwrites the authors' supplied outputs, check whether git
tracks them. Figures and `.tex` usually are, so `git diff` shows changes, but
`.dta`, `.csv` or `.pkl` outputs are often gitignored: copy those aside first
so you can compare them afterwards.
