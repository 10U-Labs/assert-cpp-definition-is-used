# Memories

- [Push to main](push-to-main.md) — commit and push straight to main, no branches or pull requests
- [Commands run in the background](commands-run-in-the-background.md) — every command that can go to the background goes there; only a quick one whose output the next call needs stays in the foreground
- [Nothing local, everything CI](nothing-local-everything-ci.md) — never run tests or linters locally; push to main and watch the CI run
- [Find a run by the full hash](find-a-run-by-the-full-hash.md) — `gh run list --commit` lists nothing for a short hash; the watch takes `git rev-parse HEAD` itself and says when it finds no run
- [Fixtures in conftest, helpers in lib](fixtures-in-conftest-helpers-in-lib.md) — shared test code that is not a fixture goes in a lib/ package; nothing imports a conftest
- [Tiers follow the standard pyramid](tiers-follow-the-standard-pyramid.md) — unit uses doubles and touches no file or libclang; integration runs real files and libclang in-process; e2e runs a subprocess
- [A sample is a file, not a literal](a-sample-is-a-file-not-a-literal.md) — C++ inputs live under the integration and e2e samples/ and lib/test_trees maps them into trees
- [mypy reads the source](mypy-reads-the-source.md) — mypy-test uses MYPYPATH=lib:src without installing, so there is no py.typed
- [Only the latest LLVM](only-the-latest-llvm.md) — CI tests one LLVM, the latest; no matrix over older releases
- [Verbose is loud at all times](verbose-is-loud-at-all-times.md) — --verbose prints every step, error and warning as it happens, flushed, with a heartbeat; never silent
