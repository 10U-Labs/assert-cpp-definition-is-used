---
name: tiers-follow-the-standard-pyramid
description: Unit tests touch no file, libclang or subprocess and use test doubles; integration tests run real files and libclang in-process; e2e tests run the installed command as a subprocess
metadata:
  type: feedback
---

# Tiers follow the standard pyramid

Each test tier means what the standard test pyramid says it means.

- **Unit** (`test/unit/`): one piece of code alone. No file is read or
  written, libclang is never loaded, and no process starts. The autouse
  `virtual_filesystem` fixture puts a fake `os` with `/work` as its working
  directory into `scanner` and `cli`. The other fixtures in
  `test/unit/conftest.py` replace `open`, `json`, `ctypes`, `Config`,
  `Library`, `Index`, `SourceRange`, `ProcessPoolExecutor`, `read_units`,
  `prepare` and `scan` with doubles from `lib/test_doubles`. A walker test
  builds its syntax tree from `FakeCursor` values.
- **Integration** (`test/integration/`): real sample files written to a
  temporary directory and real libclang, run in the test's process through
  `main` or the scanner's functions.
- **E2E** (`test/e2e/`): the installed `python -m assert_cpp_definition_is_used`
  run as a subprocess.

Unit and integration each keep 100% branch coverage on their own.

**Why:** the user asked for the tiers to use the standard pyramid's
definitions. Before, the unit tier wrote sample trees and parsed them with
libclang, which made those tests integration tests.

**How to apply:** a new test that needs a file, libclang or a process goes in
integration or e2e, not unit. Branch coverage in the unit tier comes from
doubles. When a source change calls a new libclang or filesystem function,
add a double for it in `lib/test_doubles` or the unit conftest, rather than
letting the unit tier touch the real one.
See [[a-sample-is-a-file-not-a-literal]] and [[fixtures-in-conftest-helpers-in-lib]].
