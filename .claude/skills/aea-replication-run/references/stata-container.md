# Running containerized Stata

Read before the first containerized run. The `stata*` wrappers from
editor-scripts (`~/bin/aea-scripts/`, docs:
<https://aeadataeditor.github.io/editor-scripts/>, source
`docs/scripts/stata.md` in that repo) are `docker run -it --rm -v
"$(pwd)":/project -w /project`, which is why every run starts in the package
folder. Human version: [LDI 96-04 Stata on Linux](https://labordynamicsinstitute.github.io/ldilab-manual/96-04-stata-on-linux.html),
[96-05 Debugging Stata](https://labordynamicsinstitute.github.io/ldilab-manual/96-05-debugging-stata.html).

Three of these four problems send you looking in the wrong place.

## Permissions (the expensive one)

The container runs as `uid=2000(statauser) gid=100(users)`. The common advice
`chmod -R o+w` is not enough when the host user's group is also gid 100: POSIX
matches the **group** class first and never falls through to `other`. Stata
then can't create its log and dies before running a line, while the wrapper
still exits 0. Use:

```bash
chmod -R go+w "$projectID"
```

Check with `id`. The symptom looks like an SELinux bind-mount denial; don't
chase `:z`/`:Z`. To tell them apart, test with the *actual* Stata image (a
generic `--user 2000 alpine` gets `gid=0` and misleadingly succeeds):

```bash
docker run --rm -v "$(pwd)":/project -w /project --entrypoint /bin/bash \
  <stata-image> -c 'id; touch /project/_t && echo OK'
```

## TTY and stdin

`-it` fails in a non-interactive shell. From the package folder:

```bash
script -qec "stata19 -b do master.do" /dev/null </dev/null
```

The `</dev/null` matters: `script` reads stdin, so inside a `while read` loop
it swallows the rest of the list and you silently process only the first item.

## Exit codes lie

The wrapper ends with `system-info.sh`/`docker-info.sh`, which return 0 no
matter what. Judge from the log:

```bash
grep -c "END MASTER" master.log          # sentinel present?
grep -nE "^r\([0-9]+\);" master.log      # Stata errors
grep -c '^\. do "' master.log            # programs actually executed
```

A log that stops mid-command with no `r(nnn);` and no `end of do-file` is a
killed container: check `dmesg` for `oom-kill` naming `stata-mp`. Memory
failures belong to the machine, not the code; confirm on a larger host before
recording anything about the code.

## Hygiene

- Name long runs (`docker run --name <ticket>-run ...`) so `docker stop` works;
  stopping a background shell doesn't stop a container started without `-it`.
- Files created in the container belong to uid 2000 and can't be removed from
  the host; clean them up through the container.
- Keep Python venvs and R libraries outside the package folder and mount them.
