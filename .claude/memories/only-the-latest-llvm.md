---
name: only-the-latest-llvm
description: The user builds with the latest LLVM only, so CI tests that one release and older ones get no matrix entry or work of their own
metadata:
  type: feedback
---

# Only the latest LLVM

CI runs every tier that needs libclang with one LLVM, the latest release, which
was 23 on 2026-12-15. There is no matrix over LLVM versions.

**Why:** the user said "we dont care. we use the latest llvm" about the
`e2e-tests` matrix that also ran LLVM 22.

**How to apply:** do not add an older LLVM to a job or propose work to support
one. When a newer LLVM comes out, change the `LLVM` value in the `e2e-tests`,
`integration-tests` and `test-action` jobs and the version the README names,
rather than adding a second one beside it. The checks still run only in CI, as
[[nothing-local-everything-ci]] says.
