# Running on BioHPC (Slurm, environment modules)

Read before the first run on a Cornell BioHPC host (`cbsu*`, including the
ECCO cluster `cbsueccosl01`). The general container advice in
[stata-container.md](stata-container.md) does **not** apply here. Human
version: [ECCO notes: Slurm quick start](https://labordynamicsinstitute.github.io/ecco-notes/docs/biohpc/slurm-quick-start.html),
[Software / Customizing modules](https://labordynamicsinstitute.github.io/ecco-notes/docs/biohpc/software.html#custommodules),
[SBATCH examples](https://labordynamicsinstitute.github.io/ecco-notes/docs/biohpc/sbatch.html).

## What is different

- **No Docker in Slurm jobs.** `docker1` (BioHPC's Docker wrapper) is for
  interactive use on a reserved server only, so the editor-scripts
  `stata19`/`stata18` wrappers (which call `docker1 run -it`) are out.
- **Stata is installed natively on the compute nodes** (`/usr/local/stata18`
  etc., with `stata`, `stata-se`, `stata-mp`), and is found through
  environment modules. The **login nodes** (`cbsulogin*`) have neither Stata
  nor Apptainer; checking there tells you nothing about the nodes.
- **Don't submit.** Write the job script, show it to the user, and let them
  run `sbatch`. Never call `sbatch`, `srun` or `salloc` yourself.
- **Ask which cluster** (`cbsueccosl01`, `bioslurm`, `cbsubscb`, "Slurm on
  demand") if it is not stated; the site rules for each live in
  `/programs/ai_pipelines/slurm/<cluster>.md`.

## Stata via modules

The Stata module files are not BioHPC-managed; they come from the
[biohpc-modules](https://github.com/labordynamicsinstitute/biohpc-modules)
repository, cloned once into `$HOME/privatemodules`:

```bash
# one-time setup (per user)
git clone https://github.com/labordynamicsinstitute/biohpc-modules $HOME/privatemodules
# then, in every shell or job (or add the first line to ~/.bashrc):
module load use.own
module load stata/18      # module avail stata  lists what is there
```

Check from the login node that the setup exists (this works there, even
though Stata itself does not):

```bash
bash -lc 'module load use.own && module avail stata'
```

If `use.own` lists no `stata/*`, the one-time clone is missing: tell the
user rather than falling back to Docker. Record the Stata version actually
used (often 18 rather than the authors' 19) in Replication steps.

## The job script

Start from `tools/sbatch-shell.sh` (copy it to the repo root, e.g.
`run-biohpc.sh`), which already has the module lines and the Jira start/stop
notifications. Adjust:

- `--partition` (on ECCO: `slow` default, `fast` for CPU-heavy, `lgmem`
  needs `--mem` of at least 256G), `--mem`, `--cpus-per-task` (match the
  Stata-MP core count), and a realistic `--time`.
- `JIRATICKET`: `auto` reads `config.yml`; hard-code it when the user names a
  different ticket. If the given ticket *is* the Part B sub-task, drop
  `--partb` from `jira_notify`.
- The command: `cd` into the package folder and run the master there, e.g.
  `cd "$SLURM_SUBMIT_DIR/$projectID" && stata-mp -b do code/master.do`.
  Data staging (unzipping restricted archives into the paths the code
  expects) belongs in the script too, idempotently, so the login node does
  no heavy I/O.

Natively run Stata writes as the user, so the `chmod go+w` and uid-2000
issues of the container do not arise. The exit-code caveat still does:
judge the run from the Stata log and the end sentinel, and check memory
afterwards with `sacct -j JOBID --format=JobID,State,Elapsed,MaxRSS,ExitCode`.
