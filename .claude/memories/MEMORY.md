# Memories

- [Push to main](push-to-main.md) — commit and push straight to main, no branches or pull requests
- [Commands run in the background](commands-run-in-the-background.md) — every command that can go to the background goes there; only a quick one whose output the next call needs stays in the foreground
- [Fixtures in conftest, helpers in lib](fixtures-in-conftest-helpers-in-lib.md) — shared test code that is not a fixture goes in a lib/ package; nothing imports a conftest
- [A sample is a file, not a literal](a-sample-is-a-file-not-a-literal.md) — C++ inputs live under each tier's samples/ and lib/test_trees maps them into trees
- [mypy reads the source](mypy-reads-the-source.md) — mypy-test uses MYPYPATH=lib:src without installing, so there is no py.typed
