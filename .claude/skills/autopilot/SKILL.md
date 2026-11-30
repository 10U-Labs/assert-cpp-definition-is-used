---
name: autopilot
description: Start, restart or stop the autopilot reminders, which keep the session solving the open issues without being asked and end themselves when no issue is left to take. Use when the user says "start autopilot", "go autonomous on the open issues", "restart autopilot", "stop autopilot" or "reminders off", or asks to clear the reminders. Takes "start", "restart" or "stop"; "start" and "restart" also take `--skip-label <label>`, repeatable.
---

# Autopilot

The autopilot is a set of scheduled reminders. Together they keep the session solving the open issues, in the order their `blocked by` edges set, until none is left that it can take. Then the autopilot ends itself, per "Ending itself".

The session works on one issue or several at a time: the first listed issue that no open issue blocks, and any other listed issues it chooses to add.

Starting the autopilot is the user's request to commit and push what it solves: its work goes to `main` without a further go-ahead. A push carries one commit or several and goes when the session chooses, and each push closes at least one issue, with a `Closes #N` line for each in the commit that finishes it.

Every part of the work, reading, searching and filing as well as code, is done in the session itself: no Agent or Workflow call takes any part of it.

Fetch `CronCreate`, `CronList` and `CronDelete` with `ToolSearch` first, and with them `TaskCreate` and `TaskUpdate`, which the task list is kept with.

## Reminders

A rule is a reminder only when it tells the session what to do next at the moment it fires: which work to take, to bring the task list up to date, to keep going, how to hand an issue over instead of stopping, and to end the autopilot when nothing is left. Every other rule the work is done under holds whether or not the autopilot is running, so it is a memory under `.claude/memories/`. That no test runs locally is a reminder as well, since without it the reminders that take work would draw the session to run a test locally to check the work it took.

Before a reminder is added, the test is whether its rule would still hold with the autopilot stopped. When it would, the rule is written as a memory, and it is a reminder as well only when a reminder that fires would otherwise lead the session against it, as with the tests that run in CI alone, or when the user asks for it as a reminder, as with the task list.

Each reminder is indivisible: it states one rule and names one action, so no rule can be quietly dropped from a merged block of text. A rule that names two actions is written as two reminders. The reminder that takes work is one rule, taking the issues in turn: listing them, taking the first, and listing them again once those close are its steps, so the same words hold at the first start and in the middle of work. The reminder about the task list is one rule as well, that the list holds what is left to do: adding a task, marking it, rewording it and deleting it are the steps that bring the list up to date.

Each reminder fires every fifteen minutes, on a minute of its own at least two minutes from the next, and none falls on the hour or the half hour. A reminder fires only while the session is idle, which is why every command that can run long goes in the background.

There are six. The first, on `3,18,33,48 * * * *`, is the reminder that takes work:

```text
REMINDER: Run gh issue list --state open --limit 10000 --json number,title,labels --jq 'map(select(all(.labels[]; .name != "needs decision"))) | sort_by((if any(.labels[]; .name == "memories" or .name == "autopilot") then 0 else 1 end), .number) | map({number, title, labels: [.labels[].name]})' to list the open issues no label holds back, those labelled 'memories' or 'autopilot' first and then the rest, each part lowest number first; take the first issue it lists for which gh api repos/{owner}/{repo}/issues/<number>/dependencies/blocked_by --jq '.[].state' prints no open, alone or with other listed issues you choose to solve with it, and run the same command again when they close.
```

An issue labelled `memories` or `autopilot` changes a rule the session works under, so it is taken before any other: every issue solved after it is solved under the changed rule. Such an issue that an open issue blocks still waits for its blocker, so the first issue taken can be one of the others.

The other five:

| Cron | Prompt |
| --- | --- |
| `5,20,35,50 * * * *` | `REMINDER: Bring the task list up to date with TaskCreate and TaskUpdate: a piece of work that has come up is a task on it, a task is marked in progress when its work starts and completed when it ends, a task whose work changed is reworded, a task no longer needed is deleted, and so is each completed one, so that the list holds what is left to do.` |
| `7,22,37,52 * * * *` | `REMINDER: When the listing names no issue that can be taken, end the autopilot: CronDelete every job that CronList returns.` |
| `9,24,39,54 * * * *` | `REMINDER: Continue autonomously: while an open issue can be taken, do not stop to ask or to report.` |
| `11,26,41,56 * * * *` | `REMINDER: When an issue you are working on cannot go on without a person's answer, hand it to a person by labelling it 'needs decision'.` |
| `13,28,43,58 * * * *` | `REMINDER: Run no test locally, of the unit, integration or end-to-end tier: push the tests with their code and let CI run them.` |

In a prompt, `<number>` stands for the issue being checked, and `gh api` fills in `{owner}` and `{repo}` from the repository the session runs in.

An issue can be taken when the listing names it and no open issue blocks it. A listing that names no issue has none that can be taken.

## Ending itself

The autopilot ends itself when nothing is left for it to do: no issue can be taken. That is so when no issue is open, and when each open issue carries a label that holds it back or is blocked by an open issue.

Left running, the reminders would wake the session every few minutes for nothing, until the session ends or their thirty days are up.

The reminder on `7,22,37,52 * * * *` says so every fifteen minutes, and the session does not wait for it: the moment it finds nothing left, it ends the autopilot.

1. Run the listing's command, so that what is found is how the issues stand now. When it names an issue that can be taken after all, take it and do not end.
2. Run "Stop".
3. Tell the user that the autopilot has ended and why: that no issue is open, or which label or blocking issue holds back each open one.

The watches of the runs a push started are background commands and not reminders, so they go on. A watch that ends still resumes the session, and a run found to have failed is still fixed.

The autopilot does not start again by itself. An issue opened later, or a label taken off, is picked up when the user starts the autopilot again.

## Start

Each `--skip-label <label>` puts `map(select(all(.labels[]; .name != "<label>"))) |` and a space at the very start of the listing's `--jq` program, and appends `An issue labelled '<label>' is left to a person, whatever else it carries.` to the reminder that takes work. The filter stays in the `--jq` program and never moves to `--label` or `--search`, which the sibling repositories found to send the listing through GitHub's search and its limit of 1000 issues. A `--skip-label` that names `needs decision` changes nothing, since the listing leaves that label out as it stands.

An issue is blocked while `gh api repos/{owner}/{repo}/issues/<number>/dependencies/blocked_by` lists an open issue.

1. Make sure the label the autopilot leaves to a person exists: when `gh label list --search 'needs decision' --json name --jq '.[].name'` does not print `needs decision`, create it with `gh label create 'needs decision' --description 'Left to a person' --color d876e3`.
2. Run the listing's command once, its `--skip-label` filters in place. When it names no issue that can be taken, say so, say which label or blocking issue holds back each open issue, and stop: there is nothing to schedule reminders for.
3. Call `CronList`, and `CronDelete` each job whose prompt begins `REMINDER:` and is not one of the six reminders on its own cron. That clears a reminder left from before one was changed or moved to another minute.
4. `CronCreate` with `recurring: true` each of the six reminders that is not already scheduled.
5. Tell the user how many reminders are running, that the autopilot ends itself when no issue is left that it can take, and the two limits that come with the reminders: the jobs live in this session only and are gone when it ends, and recurring jobs auto-expire after thirty days.
6. Take the first listed issue that no open issue blocks, alone or with other listed issues chosen to be solved with it, and solve them. When they close, run the listing's command again. When it names no issue that can be taken, end the autopilot, per "Ending itself".

## Restart

Run "Stop", then "Start" with the `--skip-label` flags that `restart` was given. That leaves exactly the six reminders, each with thirty fresh days. It is how a changed set of `--skip-label` flags takes effect.

## Stop

`CronDelete` every job `CronList` returns, then call `CronList` again to confirm it is empty and report how many jobs were deleted. A `CronList` that returns nothing is not a failure; say the schedule was already empty.
