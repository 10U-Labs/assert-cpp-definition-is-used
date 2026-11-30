---
name: fixtures-in-conftest-helpers-in-lib
description: Shared test code goes in a conftest.py when it is a fixture and in its own package under lib/ when it is not; nothing imports from a conftest
metadata:
  type: feedback
---

# Fixtures in conftest, helpers in lib

When tests share code, a fixture goes in the `conftest.py` of the tier that
uses it. Anything else, such as a type alias, a tree the CLI is run over, or a
sample reader, goes in its own package under `lib/`, named `test_<what>`:
`test_trees`, `test_read_sample`, `test_fixture_types`. A test module never
imports from a `conftest.py`, and `test/` carries no `__init__.py`, so every CI
job that imports a `lib/` package runs with `PYTHONPATH=lib`, or `MYPYPATH` for
mypy.

When one tier needs a fixture to behave differently, it overrides the fixture
by name in its own `conftest.py` rather than building it from a shared helper:
`test/e2e/conftest.py` redefines `run_cli` to run a subprocess, and the shared
`run_over` picks that up.

**Why:** the user set this as the convention of the sibling 10U-Labs
repositories (`assert-no-comments` is the model). This repository was forked
from `assert-python-definition-is-used`, which is older than the convention
and put `runners.py` and `samples.py` straight into `test/`.

**How to apply:** never add a helper module such as `test/runners.py`. Put what
more than one caller needs into a `lib/` package, and inline what only one
fixture uses into that fixture. See [[a-sample-is-a-file-not-a-literal]].
