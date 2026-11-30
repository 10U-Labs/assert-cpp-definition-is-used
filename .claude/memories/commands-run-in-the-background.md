---
name: commands-run-in-the-background
description: Send every command that can go to the background there, with run_in_background or Monitor, its output in a scratchpad file, and never follow it with a foreground wait
metadata:
  type: feedback
---

# Commands run in the background

Send as many commands as possible to the background: a `Bash` call with `run_in_background: true`, or `Monitor` when the events along the way matter more than the end. Only a quick command whose output the very next call needs, such as a `git status` or a file read, stays in the foreground. Installs, builds, sweeps of `gh` calls, long `grep` or `find` runs over other repositories, and every watch of a CI run go in the background.

**Why:** The user said so. A foreground command holds the turn for as long as it runs, so the user cannot type and every scheduled reminder due in that time waits behind it. A background command frees the turn as soon as it starts.

**How to apply:**

- Send the output to a file in the scratchpad and read it once the notification arrives.
- Give a command that might not end a time limit. The shell has no `timeout`, so use `perl -e 'alarm <seconds>; exec @ARGV' <command>`.
- Never follow a background command with a foreground wait: no `sleep`, no `until` loop, and no rereading of its output file until it fills.
- Go on with other work that does not depend on the result; once only the result is left to wait for, end the turn.
- Watch a CI run with `gh run watch <id> --exit-status --interval 60` inside the background command: the default polls every 3 seconds and trips GitHub's rate limit over a long run.
