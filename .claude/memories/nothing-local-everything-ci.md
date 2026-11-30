---
name: nothing-local-everything-ci
description: "Never run tests, linters or other checks locally; push to main and let the CI workflow verify the change"
metadata:
  node_type: memory
  type: feedback
  originSessionId: e4344dde-df5f-4242-9850-86528c45228a
  modified: 2026-11-30T13:44:21.953Z
---

# Nothing local, everything CI

Do not run pytest, pylint, mypy, jscpd, markdownlint, yamllint or the
`assert-*` checkers on this machine, and do not make a virtual environment
to run them in. Commit, push to `main`, find the push's runs by the full
hash, as [[find-a-run-by-the-full-hash]] says, and watch each one in the
background with `gh run watch <id> --exit-status --interval 60`. If a job
fails, read its log with `gh run view <id> --log-failed`, fix the problem,
and push again.

**Why:** the user said "nothing local. everything CI."

**How to apply:** check work by reading it carefully before a push, then
verify through CI. A push to `main` that passes every job publishes a release,
so read the change through before each push.
See [[push-to-main]] and [[commands-run-in-the-background]].
