# Worked example: sample CI audit

An invented example of the audit this skill encodes. Use it to calibrate what a full
answer looks like. **Every repo name and number here is illustrative.** Rerun the script
for current state.

## What the data showed

**Hosted spend had already been fixed.** Every private repo switched to a self-hosted
runner label between 8 Jan 19:00 and 9 Jan 04:00 UTC. Billed minutes fell from ~700/day
to 1 on 9 Jan. Month to date still read 2100 / 2000 weighted min: the account went over
the cap before the move, which is why `windows-latest` was billing-blocked from 8 Jan.

The script's per-day billing table for 2–9 Jan:

| Repo | Linux | Windows | Weighted |
|---|---|---|---|
| repo-alpha | 800 | 0 | 800 |
| repo-beta | 400 | 0 | 400 |
| repo-gamma | 220 | 0 | 220 |
| repo-delta | 40 | 90 | 220 |
| repo-epsilon | 95 | 0 | 95 |

The monthly aggregate had charged minutes to `repo-zeta` and `repo-eta`, which never ran
those jobs. That is why the script reads billing per day only.

**The burden then moved to the self-hosted runners.** Wall minutes since 9 Jan (manual
audit): repo-gamma 1600, repo-theta 900, repo-eta 880, repo-alpha 700, repo-delta 320.

**Queueing: the manual audit measured it wrongly.** It reported max waits of 180 min
(repo-iota), 160 (repo-kappa) and 130 (repo-theta) from `run_started_at − created_at`. On
a first attempt those two timestamps are equal. On a re-run, `run_started_at` is the
re-run's start. So those figures were re-run delay. Job-level waits from the script (2–9
Jan, 50 sampled runs per repo) were the real queue:

| Repo | Max job wait | Avg job wait |
|---|---|---|
| repo-lambda | 170.0 | 14.5 |
| repo-delta | 160.0 | 3.5 |
| repo-gamma | 140.0 | 28.0 |
| repo-theta | 98.0 | 10.0 |
| repo-alpha | 95.0 | 12.0 |

**Busiest trigger:** `repo-eta`'s link-check workflow, with 400 push runs in a week.
Automated commits pushed frequently, and the workflow ran on push to every branch as well
as on `pull_request`.

## The fix list it produced

1. `repo-eta` `link-check.yml`: restrict push to `branches: [main]`, add `concurrency`
   with cancel-in-progress, add a `paths:` filter.
2. `repo-gamma` `test.yml`: ~15 exec min per run on both PR and push. Add a `paths:`
   filter.
3. `repo-theta` `ci.yml`, `repo-delta` `lint.yml`: add `concurrency` (none of the top 8
   workflows had a `paths:` filter, and these two had no concurrency block either).
4. `repo-delta` `pester` on `windows-latest`: the last hosted spend (90 Windows min = 180
   weighted in a week). Moved to pwsh on the self-hosted runner.
5. `repo-mu` `ci.yml` on `ubuntu-latest` with no runner variable: real, but only ~4 min.
   It is listed for completeness, not urgency.

## How the fixes then showed up in a rerun

When the script ran on 10 Jan, fixes 1 and 3 (`repo-theta`) had already merged. The report
marked them `⚠ file changed 2026-01-09; only N runs since`. The week's load was from the
old files, so the flags no longer applied. In that state the fix is done; the next step is
`--since 2026-01-09` to measure what it bought.
