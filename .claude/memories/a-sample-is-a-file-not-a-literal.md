---
name: a-sample-is-a-file-not-a-literal
description: C++ and compile-database inputs are files under the integration and e2e tiers' samples/ directories, mapped into trees by lib/test_trees, never string literals in a test; the unit tier has no samples
metadata:
  type: feedback
---

# A sample is a file, not a literal

Source text the CLI is run over is a file under `test/<tier>/samples/`, one
folder per tree (`wide/main.cpp`, `roots/api.h`,
`commands/compile_commands.json`). `lib/test_trees` maps each path a tree is
written to onto its sample's name, and the `write_tree` fixture reads the
samples from the tier of the test that asks for them. A tier holds only the
samples its own tests use, so a tree used by several tiers is copied into each.

Only the integration and e2e tiers have samples. A unit test reads no file, so
it builds what it needs as Python values: fake cursors from `lib/test_doubles`
and compile database entries as lists of dicts. See
[[tiers-follow-the-standard-pyramid]].

A sample ends as the file it stands for ends: `.cpp`, `.h`, or `.json`.
Nothing goes under a `build/` folder in `samples/`, because `.gitignore` drops
`build/`: a compile database sample sits in its tree's folder and the tree maps
it to `build/compile_commands.json`.

A tree with no `build/compile_commands.json` of its own gets one that
`write_tree` generates, since it names the absolute temporary directory.

**Why:** the user chose the `assert-no-comments` layout for this repository.
A file's ending says what it holds, and tests assert line and column numbers
that a file shows plainly.

**How to apply:** never write C++ as a string literal in a test. When a tree
changes, change every tier's copy, because their line numbers are asserted.
Any CI job whose checker reads `.cpp`, `.h`, or `.json` leaves
`test/*/samples/` out, as the `assert-no-comments` job does with `--exclude`.
See [[fixtures-in-conftest-helpers-in-lib]].
