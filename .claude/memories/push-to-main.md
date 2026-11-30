---
name: push-to-main
description: Commits go straight to main with git push origin main; no feature branches or pull requests
metadata:
  type: feedback
---

# Push to main

Commit on `main` and push with `git push origin main`, without opening a feature branch or a pull request.

**Why:** The user said so, matching the sibling 10U-Labs repositories, which commit straight to `main`.

**How to apply:** When asked to commit or push, do it on `main`; this overrides the default of branching first on the default branch. Starting the autopilot, `.claude/skills/autopilot/SKILL.md`, is the ask for what it solves. If GitHub declines the push because of a repository rule, report that to the user instead of switching to a pull request.
