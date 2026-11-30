---
name: mypy-reads-the-source
description: mypy-test finds the package through MYPYPATH=lib:src without installing it, so the package carries no py.typed marker
metadata:
  type: feedback
---

# mypy reads the source

The `mypy-test` job does not install the package. It runs with
`MYPYPATH=lib:src`, so mypy reads `assert_cpp_definition_is_used` from `src/`
as source, and `src/assert_cpp_definition_is_used/` holds no `py.typed`.

**Why:** the user pointed to `wan-synthesizer`, `api.10ulabs.com` and
`10ulabs.com`, which type-check their tests this way. A `py.typed` was needed
only because the job used to `pip install -e .`, and mypy refuses an installed
package without the marker (`[import-untyped]`).

**How to apply:** do not add `py.typed` back, and do not add `-e .` to the
`mypy-test` install. A new source directory the tests import goes on
`MYPYPATH`.
