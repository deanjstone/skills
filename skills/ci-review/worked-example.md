# Worked example: sample CI audit

An invented example showing the shape of a full audit report and punch list. Every repo
name, date and number below is fictional. Rerun the script for current state.

## What the data showed

**Hosted spend:** Two repositories still ran on hosted runners during 12–18 Jun:

| Repo | Linux | Windows | Weighted |
|---|---|---|---|
| demo-web | 140 | 30 | 200 |
| demo-api | 65 | 0 | 65 |

Monthly aggregates can misattribute minutes across repos; rely on the per-day billing
table.

**Runner load and queueing:** Across 25 sampled runs per repo on self-hosted runners,
`demo-docs` had the highest trigger volume (120 push runs/week) because its lint workflow
ran on every branch push without a `paths:` filter. Job-level queue waits (computed from
job timestamps rather than `run_started_at − created_at`, which conflates re-run delay):

| Repo | Max job wait (min) | Avg job wait (min) |
|---|---|---|
| demo-api | 24.0 | 4.2 |
| demo-web | 18.5 | 3.1 |
| demo-docs | 11.0 | 2.0 |

## Fix list

1. `demo-docs` `lint.yml`: restrict `push` to `branches: [main]`, add `concurrency` with
   `cancel-in-progress: true`, and add a `paths:` filter.
2. `demo-web` `test.yml`: add a `paths:` filter and move the Windows job to the
   self-hosted runner.
3. `demo-api` `ci.yml`: add a `concurrency` block to cancel superseded PR runs.

## Verifying after merge

After fixes merge, rerun the audit with `--since <merge-date>` to measure the before/after
difference. Workflows modified during the window are flagged with
`⚠ file changed <date>; only N runs since` so stale runs are not misread as open issues.
