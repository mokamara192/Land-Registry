# Repository history note — commit `42355c7`

Recorded during PR1-M6. This is a history note, not an architectural decision.

## What happened

On 2026-10-23, after the M5 baseline (`08bfa71`, record `c7d4cd5`), changes were made
outside the agent session:

- the local branch `master` was renamed to `main`;
- two work-in-progress checkpoint commits were made (`2219de1`, `08dd5a5`) containing the
  in-progress M6 files;
- a merge with an unrelated GitHub history (`origin/main`, root `31ef2fa`) was completed
  with the `ours` strategy as `42355c7fc701f81f7e13b09f67868755747f80d1` (parents
  `08dd5a5`, `de9719e`) and pushed to `origin` (`github.com/mokamara192/Land-Registry`).

Because the merge used `ours`, the tree of `42355c7` is identical to `08dd5a5`. No file
from the unrelated history entered the working tree.

## Decision (project owner, 2026-10-23)

- `42355c7` is **kept** as a repository-history reconciliation marker only. `main` is not
  reset, rebased, rewritten or force-pushed.
- `2219de1` and `08dd5a5` are checkpoints, not milestone baselines.
- Code and conventions from the unrelated history (`app.modules.*`, its error codes and
  middleware) are **not** used. AGENTS.md, the ADRs and the M0–M5 architecture remain
  authoritative.
- `origin/main` is not merged again or cherry-picked. Backup branches
  (`backup-before-history-merge`, `backup-before-sync`, `origin/backup/*`) are left as
  they are.

## Practical consequence

`git log --first-parent main` shows the project's own line of work. The second parent of
`42355c7` leads into the unrelated history and should be ignored when reading project
history.
