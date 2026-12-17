# skills

Agent skills (`SKILL.md`) for coding agents: 66 skills, 59 pinned imports from upstream and 7 written here.

- **Imported skills** are copied from upstream at a pinned commit and edited only when needed. Each has an entry in `skills-lock.json` (upstream repo, path, commit, content hashes, licence, whether it is edited) and a `SOURCE` note inside its directory. The upstream licence text sits in `licenses/`. Edited imports: `architect`, `arena`, `create-verification-skill`, `diagnosing-bugs`, `explain-interface`, `handoff`, `how`, `i-have-adhd`, `interrogate`, `maintain-verification-skill`, `pr`, `principle-minimize-reader-load`, `reflect`, `spec-review`, `to-spec`, `wayfinder`, `why`, `wizard`.
- **Authored skills** are written here: `adr`, `archive-project`, `grilling`, `playwright`, `research`, `session-brief` and `tech-evaluation`. They have no lock entry and no `SOURCE` note. They get the same front matter and size checks, and no hash checks.

## Layout

```
skills/<name>/        one skill: SKILL.md plus its files, and SOURCE for an import
skills-lock.json      upstream, pinned commit and hashes for every import
licenses/             upstream licence texts
docs/diagrams/        one diagram of the import and update flow
.env.example          placeholders only: nothing here needs an environment variable today
.gitleaks.toml        the scrub rules behind scripts/scrub-scan.sh
scripts/              check.sh, import_skill.py, refresh_lock.py, update_skill.py, check_skills.py, skills_lib.py, scrub-scan.sh, scrub-body-scan.sh
tests/                unittest tests for the scripts, the workflows and the public-safety rules
```

## Commands

Python 3 and PyYAML; `gh` for imports; `gitleaks` and `jq` for the scrub scan (the scan tests skip without them).

```bash
bash scripts/check.sh                          # the local check: tests, then skills, lock and licences
                                               # (same as `pnpm run check`; CI runs it too)
bash scripts/scrub-scan.sh                     # gitleaks + personal-data rules over the tree: must print `pass (0 findings)`

# import verbatim at a pinned commit (HEAD is resolved to a SHA)
python3 scripts/import_skill.py <owner/repo> <path-to-skill> --license MIT \
    [--license-path LICENSE] [--license-scope <subdir>] [--name <local-name>] [--ref <sha>] [--status unadapted]

# after editing an imported skill (--adapted also clears the `unadapted` flag)
python3 scripts/refresh_lock.py [--adapted] <skill>

# take upstream changes into an imported skill, keeping local edits
python3 scripts/update_skill.py status [<skill> ...]                 # compare each pin with upstream HEAD, no writes
python3 scripts/update_skill.py update <skill> [--ref SHA] [--path NEW_UPSTREAM_PATH]
python3 scripts/update_skill.py resolve <skill>                      # after fixing a conflicted update
```

## How imports stay updatable

1. An import is committed **verbatim** first, so the pinned upstream commit is an exact merge base.
2. Edits go in later commits. `refresh_lock.py` then records `edited: true` and the new `localHash`; the upstream hash and commit stay.
3. `check_skills.py` fails if an unedited import differs from its upstream hash, or an edited one differs from its recorded local hash.
4. `update_skill.py update` is a three-way merge per file: base is the upstream skill at the pinned commit (checked against `upstreamHash` first, and refused if it no longer matches), ours is the directory here, theirs is the skill at the new upstream commit (HEAD unless `--ref`). A clean merge advances `ref` and the hashes. A conflict writes `<<<<<<< local` / `>>>>>>> upstream` markers, sets `status: merge-conflict` with a `pending` block, and leaves the pin where it was. Fix the files and run `resolve`. `check_skills.py` fails while a conflict is pending or markers remain. If upstream moved the skill, pass `--path`. A local rename is recorded with `upstreamName`.

`status: unadapted` in the lock means the skill still names another harness's paths or tools and is not ready to use as shipped. `check_skills.py` warns about these.

## Settings and CI

- **Private-marker screen**: `check_skills.py` fails a skill whose text holds a marker in `PRIVATE_MARKERS` (`scripts/skills_lib.py`: a Windows user path, a tailnet hostname). It is on by default; a `skills-config.json` with `{"privacyCheck": false}` turns it off, and `--privacy` forces it for one run. The value gate is `scripts/scrub-scan.sh`.
- **Runners**: every job runs on `ubuntu-latest`. The repo is public, so no job selects a self-hosted runner or reads a runner-selecting variable; `tests/test_public_safe.py` fails on each, and on `pull_request_target` or a secret beyond the read-only `GITHUB_TOKEN` in a workflow a pull request starts.
- **README guard**: [`readme-guard.yml`](.github/workflows/readme-guard.yml) (logic in [`.github/scripts/readme-guard.sh`](.github/scripts/readme-guard.sh)) runs on every pull request to `main` and every push to `main`. It fails a change that touches `package.json` scripts or `bin`, a workflow, a deploy or install script, an env template or a CLI entry point without touching a README, unless the pull request body or a commit message carries `README: not needed because <reason>`.
- **Scrub scan**: [`scrub.yml`](.github/workflows/scrub.yml) calls the reusable scan gate hosted here. The rules are `scripts/public-safe.gitleaks.toml` (shared) and `.gitleaks.toml` (repo allowlists: the content hashes in `skills-lock.json`, one example address in the verbatim `mcp-builder` reference). `bash scripts/scrub-scan.sh` runs the same scan locally.
- **Fork pull requests**: pull-request creation is limited to collaborators.

## Hosted scan workflows

Public repositories call two reusable workflows from here (a public repo cannot call a reusable workflow stored in a private one).

- [`.github/workflows/scrub-scan.yml`](.github/workflows/scrub-scan.yml) (`workflow_call`): scans a caller's tree with gitleaks and the shared rules. Inputs: optional `config`, `mode` (`head` default).
- [`.github/workflows/scrub-body-scan.yml`](.github/workflows/scrub-body-scan.yml) (`workflow_call`): post-time backstop that scans issue, PR and comment bodies. Inputs: optional `config`, `alert_user`, `flag_label`.

Both resolve their own scripts from `job.workflow_repository` and `job.workflow_sha`, the workflow file that defines the job, never from the caller, and they fail with a named error rather than fall back to the caller's repository. `github.workflow_ref` names the *caller* on a `workflow_call`, so it cannot be used for this. Pin a caller to a commit:

```yaml
jobs:
  scrub-scan:
    uses: deanjstone/skills/.github/workflows/scrub-scan.yml@<commit sha>
```

## Development

Work on a branch off `origin/main` and open a pull request; run `bash scripts/check.sh` before marking it ready, and write the tests first for a change to `scripts/`. Merge with a rebase once every check on the head commit is green; nothing is pushed to `main` directly. Nothing in this repository deploys or releases: a merge to `main` runs the check and stops.

## Licence

Copyright 2026 deanjstone. Apache-2.0 for the original content in this repo: see [`LICENSE`](LICENSE). Imported skills keep their upstream licences: see each skill's `SOURCE` note and `licenses/`.
