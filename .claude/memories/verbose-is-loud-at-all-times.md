---
name: verbose-is-loud-at-all-times
description: "--verbose must print every step, error and warning as it happens, flushed, and never go silent long enough to look stuck"
metadata:
  node_type: memory
  type: feedback
  originSessionId: e4344dde-df5f-4242-9850-86528c45228a
  modified: 2026-11-30T13:26:13.325Z
---

# Verbose is loud at all times

`--verbose` reports each step of the run as it happens: regular actions,
errors and warnings alike. Each line is flushed as it is written, and no stage
may go quiet long enough to look stuck. A long stage gets a heartbeat line.

**Why:** the user asked to "ensure this is loud at all times, including for
regular actions, errors, and warnings". Verbose used to print a "Parsing:"
line for every unit up front and then nothing until the scan ended, so a long
run in CI looked hung.

**How to apply:** when adding a stage or a new kind of problem, have it print
through `say` (stdout) or `complain` (stderr, `Error:` or `Warning:`) in
`cli.py` at the moment it happens, not only in the closing summary. Work that
runs in a worker reports back through the scanner's `Progress` callbacks,
which `cli.Loud` prints. The heartbeat is `scanner.HEARTBEAT` (30 seconds),
which the integration tests shrink with the `quick_heartbeat` fixture.
