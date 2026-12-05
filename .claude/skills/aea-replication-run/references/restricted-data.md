# Restricted data: find it and wire it up

Read when Jira says data is privately available, or the README describes data
not in the deposit. Human version:
[LDI 94-03 Accessing privately provided data](https://labordynamicsinstitute.github.io/ldilab-manual/94-03-private-data.html).
Tool docs (in this repo): `docs/tools/jira/96-90-jira_get_info.md`,
`docs/tools/repository/96-90-list_box_files.md`,
`docs/tools/download/96-90-download_box_private.md`.

## Where is it?

`jira_get_info.py` doesn't expose the Box fields; query them directly:

| Field | Meaning |
|---|---|
| `customfield_10518` | Restricted data Box **Folder ID**, the one the download tools take |
| `customfield_10352` | Restricted data Box location (human-readable URL) |
| `customfield_10115` | `DCAF_Access_Restrictions_V2`: how obtainable, whether shareable privately |
| `customfield_10093` | Working location of restricted data |

```bash
curl -s -u "$JIRA_USERNAME:$JIRA_API_KEY" -H "Accept: application/json" \
  "$JIRA_URL/rest/api/3/issue/<TICKET>?fields=customfield_10518,customfield_10352,customfield_10115,customfield_10093"
```

(Credentials unset → `source ~/.envvars`; still unset → tell the user.)

**A Box Folder ID with no local `restricted/` means the data exists and you
haven't fetched it**, not that the package can't run:

```bash
python3 tools/list_box_files.py <NNNN>        # inspect first
python3 tools/download_box_private.py <NNNN>  # lands in ./restricted
```

Jira says restricted data should exist but no Box folder is recorded and none
arrived → a finding and a question for the editor, not something to work
around.

## Making it visible to the container

The container mounts only the package folder. Keep restricted files out of the
deposit proper and link them in with a **hard link** (a symlink pointing outside
the mount dangles inside the container; a copy wastes space and is easier to
commit by accident):

```bash
mkdir -p "$projectID"/data
ln <restricted-dir>/<file>.dta "$projectID"/data/<file>.dta
```

Expect to adapt:

- Hard links need one filesystem. Across mounts, copy into the gitignored
  `data/` instead.
- The code may not expect `data/`. Place files where the programs `use` them;
  a hard-coded absolute path is a finding.
- What arrives may not be analysis-ready (archives, split files, different
  names). Renaming to satisfy the code is a change worth recording.
- Some data can't leave its secure environment. Then the run happens there or
  not at all; say so plainly.

**Before the first run**, confirm `.gitignore` covers `**/data/*` and `*.dta`
and check with `git check-ignore -v <path>`. Restricted data committed to a
shared repo can't be undone by deleting the file.
