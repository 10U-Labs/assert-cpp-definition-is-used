---
name: find-a-run-by-the-full-hash
description: gh run list --commit lists nothing for a short hash; have the watch command take the full hash from git rev-parse HEAD itself and fail loudly when it finds no run
metadata:
  node_type: memory
  type: feedback
  originSessionId: e4344dde-df5f-4242-9850-86528c45228a
  modified: 2026-11-30T13:44:17.911Z
---

# Find a run by the full hash

Find a push's runs by the full forty-character hash, which the command takes
from `git rev-parse HEAD` itself. Never type out a hash, and never use the
short one that `git log --oneline`, `git commit` or the screen shows.

**Why:** `gh run list --commit` matches only the full hash. A short one lists
no run and raises no error, which looks the same as a run that has not
started. On 2026-11-30 two watchers here were given `27b9453` and `481e1af`.
The first printed nothing and exited 0 while `integration-tests` failed. The
second kept polling after both of its runs had passed. The user had to ask
whether it was stuck.

**How to apply:**

- Start the background watch with `sha=$(git rev-parse HEAD) &&` and pass
  `--commit "$sha"` to every `gh run list`.
- A push to `main` starts `release` when it touches `src`, `test`, `lib`,
  `action.yml`, `pyproject.toml` or a workflow, and `markdownlint` when it
  touches a `.md` file or its workflow. It can start one run, both, or none.
- Wait until a run is listed, watch every run listed, and then list the
  runs again with `--json workflowName,conclusion`. Print that final list,
  so the output names each run's outcome.
- If no run is listed in time, print `no run for $sha` and exit nonzero.
- Read empty output from a watcher as a broken watcher, never as a pass.
- The change is done only when every run that started is green, not when
  the first one is. A green `release` publishes a release.

The watch runs in the background, per [[commands-run-in-the-background]].
The rest of the push-and-watch loop is in [[nothing-local-everything-ci]].
